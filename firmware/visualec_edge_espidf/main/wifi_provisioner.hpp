#pragma once

#include <string>

inline bool valid_device_token(const std::string &token)
{
    return !token.empty() && token != "change-this-edge-token" && token != "replace-with-a-long-random-token" &&
           token.size() <= 255 && token.find_first_of("\r\n") == std::string::npos &&
           token.find('\0') == std::string::npos;
}

struct EdgeNetworkConfig {
    std::string ssid;
    std::string password;
    std::string ws_url;
    std::string device_token;
};

// Loads network configuration from NVS ("visualec" namespace).
// Leaves Wi-Fi credentials empty if no network has been provisioned.
bool load_edge_network_config(EdgeNetworkConfig &out_config);

// Saves network configuration to NVS ("visualec" namespace).
bool save_edge_network_config(const EdgeNetworkConfig &config);

// Starts the local asynchronous HTTP web server on port 80 (non-blocking).
// Serves the setup web UI at "/" and handles POST "/save" to update credentials.
void start_web_config_server(const EdgeNetworkConfig &current_config);
