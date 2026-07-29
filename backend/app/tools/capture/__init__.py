"""标定工具注册"""
from backend.app.tools import register_tool
from backend.app.tools.capture.of import OFCaptureTool
from backend.app.tools.capture.nor import NORCaptureTool
from backend.app.tools.capture.epm import EPMCaptureTool
from backend.app.tools.capture.three_chamber import ThreeChamberCaptureTool

register_tool("capture", "of_auto", OFCaptureTool)
register_tool("capture", "nor_auto", NORCaptureTool)
register_tool("capture", "epm_auto", EPMCaptureTool)
register_tool("capture", "3ct_auto", ThreeChamberCaptureTool)
