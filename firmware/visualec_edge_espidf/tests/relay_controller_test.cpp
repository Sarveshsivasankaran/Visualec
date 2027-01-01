#include "relay_controller.hpp"

// Return the failing line to the runner. The test clock is in microseconds.
#define CHECK(condition) do { if (!(condition)) return __LINE__; } while (false)

extern "C" int check_controller()
{
    RelayController c;
    c.begin(nullptr);
    CHECK(!c.configure_relay(0, 4, true));
    CHECK(c.configure_relay(1, 4, true));
    CHECK(c.configure_zone(1, 1, true));
    CHECK(!c.configure_zone(9, 1, true));
    CHECK(!c.relay_state(1) && levels[4] == 1);
    c.configure_delays(1, 2, 3);
    c.set_link_connected(true, 1);
    c.update_zone(1, true, 100);
    c.tick(1'000'099);
    CHECK(!c.relay_state(1));
    c.tick(1'000'100);
    CHECK(c.relay_state(1) && levels[4] == 0);

    c.update_zone(1, false, 1'000'150);
    c.note_occupancy_heartbeat(2'000'150);
    c.tick(3'000'149);
    CHECK(c.relay_state(1));
    c.note_occupancy_heartbeat(3'000'150);
    c.tick(3'000'150);
    CHECK(!c.relay_state(1));

    c.manual_override(1, true, 0.5f, 3'000'200);
    CHECK(c.relay_state(1));
    c.tick(3'500'200);
    CHECK(!c.relay_state(1));
    c.manual_override(1, true, 30, 3'500'250);
    c.set_emergency(true);
    c.tick(3'500'251);
    CHECK(!c.relay_state(1));
    c.manual_override(1, true, 30, 3'500'252);
    CHECK(!c.relay_state(1));
    c.set_emergency(false);
    c.tick(3'500'253);
    CHECK(!c.relay_state(1));

    // Reconnect alone must not renew the watchdog or revive an expired command.
    c.note_occupancy_heartbeat(4'000'000);
    c.manual_override(1, true, 30, 4'000'001);
    c.set_link_connected(false, 4'000'002);
    c.set_link_connected(true, 5'000'000);
    c.tick(6'999'999);
    CHECK(c.relay_state(1));
    c.tick(7'000'000);
    CHECK(!c.relay_state(1));
    c.update_zone(1, false, 7'000'001);
    c.tick(7'000'002);
    CHECK(!c.relay_state(1));

    // A command refused for missing input must never execute later.
    c.manual_override(1, true, 10, 8'500'000);
    CHECK(!c.relay_state(1));
    c.note_occupancy_heartbeat(8'500'010);
    c.tick(8'500'011);
    CHECK(!c.relay_state(1));

    c.update_zone(1, true, 9'000'000);
    c.tick(10'000'000);
    CHECK(c.relay_state(1));
    c.configure_zone(1, 0, false);
    c.note_occupancy_heartbeat(10'000'010);
    c.tick(10'000'011);
    CHECK(!c.relay_state(1) && !c.zone_state(1));
    // An in-flight occupancy update during emergency cannot re-arm the relay.
    c.configure_zone(1, 1, true);
    c.set_emergency(true);
    c.update_zone(1, true, 11'000'000);
    c.note_occupancy_heartbeat(11'000'000);
    c.set_emergency(false);
    CHECK(!c.manual_override(1, true, 1, 11'000'001));
    c.tick(12'000'000);
    CHECK(!c.zone_state(1) && !c.relay_state(1));
    c.update_zone(1, true, 12'000'001);
    c.tick(13'000'001);
    CHECK(c.zone_state(1) && c.relay_state(1));
    return 0;
}

#ifndef __wasm__
int main() { return check_controller(); }
#endif
