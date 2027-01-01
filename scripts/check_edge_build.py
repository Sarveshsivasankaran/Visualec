"""Build the ESP32-S3 bootstrap image with ESP-Clang in a fresh directory.

This is an offline compile and partition-size check, never a release or flash path.
Use the ESP-IDF Python environment with the Espressif Clang tools activated.
"""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys


FIRMWARE = Path(__file__).resolve().parents[1] / "firmware" / "visualec_edge_espidf"


def replace_once(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    if text.count(old) != 1:
        raise ValueError(f"Unexpected ESP-DL source in {path}. Review the compatibility changes.")
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")


def prepare_esp_dl(dl: Path) -> None:
    # Match the prebuilt S3 FBS archive. GCC uses unsigned long for uint32_t
    # on this target, while ESP-Clang uses unsigned int. C++ mangles them differently.
    if "version: 3.3.11" not in (dl / "idf_component.yml").read_text().splitlines():
        raise ValueError("The ESP-Clang check requires ESP-DL 3.3.11")
    fbs = dl / "fbs_loader" / "include" / "fbs_model.hpp"
    for signature in ("get_operation_parameter(std::string node_name, int index = 1, ",
                      "get_parameter(std::string tensor_name, "):
        replace_once(fbs, signature + "uint32_t caps", signature + "unsigned long caps")
    for name in ("tool/include/dl_tool.hpp", "tool/src/dl_tool.cpp"):
        replace_once(dl / "dl" / name, "malloc_aligned(size_t size, uint32_t caps)",
                     "malloc_aligned(size_t size, unsigned long caps)")
    for name, spaces, default in (("tensor/include/dl_tensor_base.hpp", 15, " = MALLOC_CAP_DEFAULT"),
                                  ("tensor/src/dl_tensor_base.cpp", 23, "")):
        indent = "\n" + " " * spaces
        args = indent.join(["const std::vector<int> &exponents,",
                            "dtype_t dtype" + (" = DATA_TYPE_FLOAT" if default else "") + ",",
                            "bool deep" + (" = true" if default else "") + ",",
                            "uint32_t caps" + default + ")"])
        replace_once(dl / "dl" / name, args, args.replace("uint32_t caps", "unsigned long caps"))

    # BMP rows are aligned to four bytes. Clang cannot initialize a variable-length array.
    replace_once(dl / "vision/image/dl_image_bmp.cpp",
                 "uint8_t padding[row_stride_padded - row_stride]{};", "uint8_t padding[4]{};")
    # Disable problematic Xtensa vectorization in ESP-DL only. Optimize model
    # registration for size so both original 3 MiB OTA slots remain usable.
    replace_once(dl / "CMakeLists.txt",
                 "component_compile_options(-ffast-math -O3 -Wno-error=format=-Wno-format)",
                 "component_compile_options(-ffast-math -O2 -fno-vectorize -fno-slp-vectorize -Wno-error)\n"
                 "set_property(SOURCE dl/model/src/dl_model_base.cpp APPEND PROPERTY COMPILE_OPTIONS -Oz)")


def stage(destination: Path) -> None:
    if destination.is_relative_to(FIRMWARE):
        raise ValueError("Choose a directory outside the firmware source tree")
    destination.mkdir(parents=True, exist_ok=False)
    for name in ("CMakeLists.txt", "partitions.csv", "sdkconfig.defaults"):
        shutil.copyfile(FIRMWARE / name, destination / name)
    for name in ("main", "components"):
        shutil.copytree(FIRMWARE / name, destination / name)
    # Local component names let IDF resolve REQUIRES without the network or
    # updating the managed dependency cache in the user's checkout.
    for component in (FIRMWARE / "managed_components").glob("espressif__*"):
        if component.is_dir():
            shutil.copytree(component, destination / "components" / component.name.removeprefix("espressif__"))
    prepare_esp_dl(destination / "components" / "esp-dl")
    replace_once(destination / "main/CMakeLists.txt", "REQUIRES driver", "REQUIRES cjson driver")
    for component in ("main", "components/visualec_pico", "components/pedestrian_detect"):
        with (destination / component / "CMakeLists.txt").open("a", encoding="utf-8") as stream:
            stream.write("\ntarget_compile_options(${COMPONENT_LIB} PRIVATE "
                         "-Wno-error=string-plus-int -Wno-error=format)\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="New directory for the isolated compile check")
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    if not os.environ.get("IDF_PATH") or not shutil.which("cmake") or not shutil.which("ninja"):
        parser.error("Activate the ESP-IDF environment first")
    if "esp-20.1.1" not in subprocess.check_output(["clang", "--version"], text=True):
        parser.error("Activate ESP-Clang 20.1.1 for this check")
    dest = args.directory.resolve()
    stage(dest)
    env = dict(os.environ, IDF_TARGET="esp32s3", IDF_TOOLCHAIN="clang", IDF_COMPONENT_MANAGER="0")
    for name in ("SDKCONFIG", "SDKCONFIG_DEFAULTS", "VISUALEC_MODEL_ARTIFACT"):
        env.pop(name, None)
    subprocess.run(["cmake", "-G", "Ninja", "-S", ".", "-B", "out", "-DIDF_TARGET=esp32s3",
                    "-DIDF_TOOLCHAIN=clang", f"-DPYTHON={Path(sys.executable).as_posix()}"],
                   env=env, cwd=dest, check=True)
    subprocess.run(["cmake", "--build", "out", "--parallel", str(args.jobs)],
                   env=env, cwd=dest, check=True)


if __name__ == "__main__":
    main()
