# -*- coding: utf-8 -*-
"""编辑 metadata 对话框"""
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFormLayout,
    QLineEdit, QComboBox,
)


class MouseEditDialog(QDialog):
    def __init__(self, mouse_id, metadata, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"编辑 {mouse_id} metadata")
        self.setMinimumWidth(350)

        layout = QFormLayout(self)

        self._edit_cage = QLineEdit(metadata.get("cage", ""))
        layout.addRow("笼号:", self._edit_cage)

        self._cmb_sex = QComboBox()
        self._cmb_sex.addItems(["", "M", "F"])
        self._cmb_sex.setCurrentText(metadata.get("sex", ""))
        layout.addRow("性别:", self._cmb_sex)

        self._edit_genotype = QLineEdit(metadata.get("genotype", ""))
        layout.addRow("基因型:", self._edit_genotype)

        self._edit_treatment = QLineEdit(metadata.get("treatment", ""))
        layout.addRow("处理:", self._edit_treatment)

        btn_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_metadata(self):
        return {
            "cage": self._edit_cage.text().strip(),
            "sex": self._cmb_sex.currentText(),
            "genotype": self._edit_genotype.text().strip(),
            "treatment": self._edit_treatment.text().strip(),
        }
