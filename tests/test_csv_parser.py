from __future__ import annotations

import unittest
from io import BytesIO

import pandas as pd

from app.main import parse_uploaded_file


class CsvParserTests(unittest.TestCase):
    def test_parse_csv_with_defaults_and_priority_mapping(self) -> None:
        content = (
            'Address,priority,work_start\n'
            '"г. Ростов-на-Дону, ул. Пушкинская, 1",vip,08:30\n'
            '"г. Ростов-на-Дону, ул. Зорге, 10",обычный,\n'
        ).encode("utf-8")

        clients, warnings = parse_uploaded_file(content, "clients.csv", max_clients=100)

        self.assertEqual(len(clients), 2)
        self.assertEqual(clients[0].priority, "VIP")
        self.assertEqual(clients[1].priority, "Standart")
        self.assertEqual(clients[1].work_start, "09:00")
        self.assertEqual(warnings, [])

    def test_parse_xlsx_with_coordinates(self) -> None:
        dataframe = pd.DataFrame(
            [
                {
                    "Номер объекта": 10,
                    "Адрес объекта": "г. Ростов-на-Дону, пр. Соколова, 62",
                    "Latitude": 47.2277,
                    "Longitude": 39.7189,
                    "Уровень клиента": "ВИП",
                }
            ]
        )
        buffer = BytesIO()
        dataframe.to_excel(buffer, index=False)

        clients, warnings = parse_uploaded_file(buffer.getvalue(), "clients.xlsx", max_clients=100)

        self.assertEqual(len(clients), 1)
        self.assertEqual(clients[0].id, 10)
        self.assertAlmostEqual(clients[0].latitude, 47.2277)
        self.assertEqual(clients[0].priority, "VIP")
        self.assertEqual(warnings, [])

    def test_empty_addresses_become_warnings(self) -> None:
        content = (
            "Адрес\n"
            "\"\"\n"
            '"г. Ростов-на-Дону, ул. Большая Садовая, 115"\n'
        ).encode("utf-8")

        clients, warnings = parse_uploaded_file(content, "simple.csv", max_clients=100)

        self.assertEqual(len(clients), 1)
        self.assertTrue(any("пустой адрес" in warning for warning in warnings))


if __name__ == "__main__":
    unittest.main()
