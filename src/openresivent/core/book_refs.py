"""书稿编号映射；更新书稿编号时不改变数值计算。"""

from functools import lru_cache

import yaml

from openresivent.core.provenance import parameter_data_path


@lru_cache(maxsize=1)
def book_ref(kind: str, key: str) -> str:
    """获取编号；参数为编号类别与语义键，返回书稿编号。"""
    with parameter_data_path("book_refs.yaml").open(encoding="utf8") as stream:
        mapping = yaml.safe_load(stream)
    return str(mapping[kind][key])


def equation_label(key: str) -> str:
    """返回与本书统一的 LaTeX 公式编号。"""
    chapter, number = book_ref("equations", key).split("-", 1)
    return rf"({chapter}\text{{-}}{number})"
