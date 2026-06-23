"""Year/month tree browser for the time dimension."""

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QTreeWidget, QTreeWidgetItem, QLabel,
)
from PyQt6.QtCore import pyqtSignal, Qt

MONTH_NAMES_CN = [
    "", "一月", "二月", "三月", "四月", "五月", "六月",
    "七月", "八月", "九月", "十月", "十一月", "十二月",
]


class TimeBrowserWidget(QWidget):
    """Year/month tree browser for the time dimension.

    Tree structure:
    - 2024 (342 photos)
      - 一月 (28)
      - 二月 (31)
      - ...
    - 2023 (215 photos)
      - ...

    Clicking a year node shows all photos for that year.
    Clicking a month node filters to that specific month.
    """

    node_selected = pyqtSignal(int, int)  # year, month (0 = all months)

    def __init__(self, parent=None):
        super().__init__(parent)

        self._header_label = QLabel("按拍摄日期浏览")
        self._header_label.setStyleSheet(
            "font-weight: bold; padding: 6px; color: #555;"
        )

        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(16)
        self.tree.setAnimated(True)
        self.tree.setExpandsOnDoubleClick(True)
        self.tree.itemClicked.connect(self._on_item_clicked)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._header_label)
        layout.addWidget(self.tree)
        self.setLayout(layout)

    def populate(self, years: list[dict]) -> None:
        """Populate the tree from aggregated data.

        Args:
            years: [{year, count, months: [{month, count}]}]
        """
        self.tree.clear()

        if not years:
            empty_item = QTreeWidgetItem(self.tree)
            empty_item.setText(0, "暂无照片")
            empty_item.setFlags(Qt.ItemFlag.NoItemFlags)
            return

        for y in sorted(years, key=lambda x: x["year"], reverse=True):
            year_item = QTreeWidgetItem(self.tree)
            year_item.setText(
                0, f"📅 {y['year']} 年  ({y['count']} 张)"
            )
            year_item.setData(0, Qt.ItemDataRole.UserRole, (y["year"], 0))
            year_item.setFlags(
                year_item.flags()
                | Qt.ItemFlag.ItemIsAutoTristate
                | Qt.ItemFlag.ItemIsUserCheckable
            )

            months = y.get("months", [])
            for m in sorted(months, key=lambda x: x["month"]):
                month_name = MONTH_NAMES_CN[m["month"]]
                month_item = QTreeWidgetItem(year_item)
                month_item.setText(
                    0, f"📆 {month_name}  ({m['count']} 张)"
                )
                month_item.setData(
                    0, Qt.ItemDataRole.UserRole, (y["year"], m["month"])
                )

            # Expand the most recent year by default
            if y == sorted(years, key=lambda x: x["year"], reverse=True)[0]:
                year_item.setExpanded(True)

    def _on_item_clicked(
        self, item: QTreeWidgetItem, column: int
    ) -> None:
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if data:
            year, month = data
            self.node_selected.emit(year, month)
