from app.database import SessionLocal
from app.models import Relay

HELLO = {"type": "hello", "protocol": 1, "input_width": 288, "input_height": 160}
TOKEN = {"x-device-token": "test-device-only"}


def test_relay_crud_and_multi_load_zone_assignment(client):
    with client.websocket_connect("/ws/edge", headers=TOKEN) as ws:
        ws.send_json(HELLO)
        assert ws.receive_json()["type"] == "hello_ack"
        initial_config = ws.receive_json()
        assert len(initial_config["relays"]) == 3

        created = client.post("/api/relays", json={
            "name": "Desk Fan",
            "gpio_pin": 7,
            "rated_wattage": 45,
            "appliance_type": "fan",
            "active_low": True,
        })
        assert created.status_code == 201
        relay4 = created.json()
        assert relay4["id"] == 4
        assert relay4["name"] == "Desk Fan"
        assert relay4["gpio_pin"] == 7
        assert relay4["rated_wattage"] == 45
        assert relay4["appliance_type"] == "fan"

        config_after_create = ws.receive_json()
        assert [r["id"] for r in config_after_create["relays"]] == [1, 2, 3, 4]
        assert config_after_create["relays"][3] == {"id": 4, "gpio_pin": 7, "active_low": True}

        zones = client.get("/api/zones").json()
        zones[0]["relay_ids"] = [1, 4]
        saved = client.put("/api/zones", json=zones)
        assert saved.status_code == 200
        assert [z["relay_ids"] for z in saved.json()] == [[1, 4], [2], [3]]

        config_after_zone = ws.receive_json()
        assert config_after_zone["zones"][0]["relay_ids"] == [1, 4]

        fifth = client.post("/api/relays", json={"name": "Extra", "gpio_pin": 15, "rated_wattage": 12})
        assert fifth.status_code == 409

        updated = client.put("/api/relays/4", json={
            "name": "Ceiling Fan",
            "gpio_pin": 15,
            "rated_wattage": 55,
            "appliance_type": "fan",
            "active_low": False,
        })
        assert updated.status_code == 200
        assert updated.json()["name"] == "Ceiling Fan"
        assert updated.json()["gpio_pin"] == 15
        assert updated.json()["rated_wattage"] == 55
        assert updated.json()["active_low"] is False
        config_after_update = ws.receive_json()
        assert config_after_update["relays"][3] == {"id": 4, "gpio_pin": 15, "active_low": False}

        deleted = client.delete("/api/relays/4")
        assert deleted.status_code == 204
        config_after_delete = ws.receive_json()
        assert [r["id"] for r in config_after_delete["relays"]] == [1, 2, 3]
        assert [z["relay_ids"] for z in client.get("/api/zones").json()] == [[1], [2], [3]]


def test_relay_validation_rejects_reserved_duplicate_and_last_delete(client):
    assert client.post("/api/relays", json={"name": "Bad USB", "gpio_pin": 19, "rated_wattage": 9}).status_code == 422
    assert client.post("/api/relays", json={"name": "Bad Flash", "gpio_pin": 30, "rated_wattage": 9}).status_code == 422
    assert client.post("/api/relays", json={"name": "Dup Pin", "gpio_pin": 4, "rated_wattage": 9}).status_code == 422

    assert client.delete("/api/relays/3").status_code == 204
    assert client.delete("/api/relays/2").status_code == 204
    assert client.delete("/api/relays/1").status_code == 409
    with SessionLocal() as db:
        assert len(db.query(Relay).all()) == 1
