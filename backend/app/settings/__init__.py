"""家庭级模型与检索配置：schema（形状校验）、service（合并/保存/测试）、reindex（向量重建）。"""

from app.settings.schema import EMBED_DIM, HouseholdConfig
from app.settings.service import EffectiveConfig, load_config, save_config, test_config

__all__ = [
    "EMBED_DIM",
    "EffectiveConfig",
    "HouseholdConfig",
    "load_config",
    "save_config",
    "test_config",
]
