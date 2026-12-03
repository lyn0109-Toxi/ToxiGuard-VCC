"""Regression checks for the stability chart description and observations."""
import unittest
from unittest.mock import patch

import numpy as np

from stability_trend import study
from stability_trend_ui import graph, observation_table


class ObservationTableTests(unittest.TestCase):
    def setUp(self):
        self.groups = {
            "Batch A": (np.array([0., 3., 6., 12.]), np.array([1., 2., 3., 4.])),
            "Batch B": (np.array([0., 3., 6., 9.]), np.array([4., 3., 2., 1.])),
        }

    def test_upper_limit_equality_and_common_window_english(self):
        table = observation_table(self.groups, "Batch A", 3., 1, 6., "en")
        self.assertEqual(list(table.columns), ["Batch", "Time (months)", "Observed value", "Entered criterion comparison", "Common observation window"])
        self.assertEqual(table["Observed value"].tolist(), [1., 2., 3., 4.])
        self.assertEqual(table["Entered criterion comparison"].tolist(), ["Within criterion", "Within criterion", "Within criterion", "Outside criterion"])
        self.assertEqual(table["Common observation window"].tolist(), ["Within window", "Within window", "Within window", "After window"])

    def test_lower_limit_equality_and_selected_batch_korean(self):
        table = observation_table(self.groups, "Batch B", 3., -1, 6., "ko")
        self.assertEqual(list(table.columns), ["배치", "시점 (개월)", "실측값", "입력 기준 비교", "공통 관측 구간"])
        self.assertEqual(table["배치"].tolist(), ["Batch B"] * 4)
        self.assertEqual(table["시점 (개월)"].tolist(), [0., 3., 6., 9.])
        self.assertEqual(table["실측값"].tolist(), [4., 3., 2., 1.])
        self.assertEqual(table["입력 기준 비교"].tolist(), ["기준 이내", "기준 이내", "기준 밖", "기준 밖"])
        self.assertEqual(table["공통 관측 구간"].tolist(), ["구간 이내", "구간 이내", "구간 이내", "구간 이후"])


class ChartDescriptionTests(unittest.TestCase):
    def test_description_is_localized_and_escapes_user_values(self):
        batch, unit = 'B"<tag>&', '%"<unit>&'
        groups = {batch: (np.array([0., 3., 6., 12.]), np.array([.1, .15, .2, .25]))}
        horizon, fits, _, _ = study(groups, .5)
        for lang, label in [("en", "An observation table follows the chart."),
                            ("ko", "관측값 표가 그래프 아래에 있습니다.")]:
            with self.subTest(lang=lang), patch("stability_trend_ui.components.html") as render:
                graph(groups, fits, batch, .5, [], horizon, lang, unit, 1)
                html = render.call_args.args[0]
                self.assertIn('role="img" aria-label=', html)
                self.assertIn("B&quot;&lt;tag&gt;&amp;", html)
                self.assertIn("%&quot;&lt;unit&gt;&amp;", html)
                self.assertIn(label, html)
                self.assertNotIn('B"<tag>&', html)


if __name__ == "__main__":
    unittest.main()
