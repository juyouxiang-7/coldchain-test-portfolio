"""后台页面对象包：按页面拆分，统一从 pages.backend 导出（import 路径保持不变）。"""

from .base import BackendPage
from .auth import LoginPage, IndexPage
from .purchase import PurchasePage
from .customs import CustomsPage
from .task import TaskPage
from .temperature import TemperaturePage
from .exception import ExceptionPage
from .goods import GoodsPage
from .supplier import SupplierPage, RecyclePage
from .trace import TracePage
from .warehouse import WarehousePage
from .node import NodePage
from .route import RoutePage
from .vehicle import VehiclePage
from .driver import DriverPage
from .user import UserPage
from .role import RolePage
from .audit import AuditPage
from .import_page import ImportPage
from .register import RegisterPage
from .notice import NoticePage

__all__ = [
    "BackendPage",
    "LoginPage",
    "IndexPage",
    "PurchasePage",
    "CustomsPage",
    "TaskPage",
    "TemperaturePage",
    "ExceptionPage",
    "GoodsPage",
    "SupplierPage",
    "RecyclePage",
    "TracePage",
    "WarehousePage",
    "NodePage",
    "RoutePage",
    "VehiclePage",
    "DriverPage",
    "UserPage",
    "RolePage",
    "AuditPage",
    "ImportPage",
    "RegisterPage",
    "NoticePage",
]
