from __future__ import annotations

import unittest

from app.main import ClientRecord, StartLocation, optimize_route


class RouteOptimizerTests(unittest.TestCase):
    def test_vip_client_has_priority_when_windows_allow(self) -> None:
        start_location = StartLocation(latitude=47.2220, longitude=39.7200, address="Офис")
        clients = [
            ClientRecord(
                id=1,
                address="Обычный близко",
                latitude=47.2230,
                longitude=39.7210,
                priority="Standart",
            ),
            ClientRecord(
                id=2,
                address="VIP дальше",
                latitude=47.2360,
                longitude=39.7360,
                priority="VIP",
            ),
        ]

        route, skipped, summary = optimize_route(clients, "09:00", 30, start_location)

        self.assertEqual(route[0].client.id, 2)
        self.assertEqual(len(skipped), 0)
        self.assertEqual(summary.visited_clients, 2)

    def test_missing_coordinates_and_closed_windows_become_skipped(self) -> None:
        start_location = StartLocation(latitude=47.2220, longitude=39.7200, address="Офис")
        clients = [
            ClientRecord(
                id=1,
                address="Доступный клиент",
                latitude=47.2240,
                longitude=39.7220,
                priority="Standart",
            ),
            ClientRecord(
                id=2,
                address="Нет координат",
                latitude=None,
                longitude=None,
                priority="VIP",
            ),
            ClientRecord(
                id=3,
                address="Позднее окно",
                latitude=47.2400,
                longitude=39.7400,
                work_start="09:00",
                work_end="09:20",
                priority="Standart",
            ),
        ]

        route, skipped, summary = optimize_route(clients, "09:00", 30, start_location)

        self.assertEqual(len(route), 1)
        self.assertEqual(route[0].client.id, 1)
        self.assertEqual(summary.skipped_clients, 2)
        self.assertTrue(any("Нет координат" in item.reason for item in skipped))


if __name__ == "__main__":
    unittest.main()
