"""运行当前独立模型测试；历史Mock专用检查保留在audit。"""
import unittest
from test_dust_model import DustModelTests

# 命令行执行全部解析、边界与随机机制检查。
if __name__ == "__main__":
    unittest.main(verbosity=2)
