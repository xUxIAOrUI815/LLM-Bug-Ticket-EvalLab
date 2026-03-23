## 快速开始
docker compose up -d

虚拟环境中
pip install "SQLAlchemy>=2.0" asyncpg alembic


## alembic 部分
在requirements中添加 alembic
在backend目录执行
alembic init alembic
会生成
alembic/
  env.py
  script.py.mako
  versions/
alembic.ini


## db文件夹

### base.py

定义数据库模型的基类，数据库模型的公共模板，避免重复代码

1. 封装所有模型的通用字段（如 id、创建时间、更新时间、删除标记等）
2. 定义通用方法（如数据序列化、软删除、时间格式化等）
3. 初始化ORM框架的基础类（如 SQLAlchemy 的declarative_base）

### session.py

管理数据库会话，应用程序与数据库之间的连接桥梁

1. 创建和配置数据库连接会话
2. 封装会话的获取、提交、回滚、关闭逻辑
3. 统一管理数据库连接池（避免频繁创建和销毁数据库连接）

### models.py

定义具体的数据库模型（表结构）对应数据库中的实际表

1. 继承 base.py 中的基类，定义具体表的字段和约束
2. 配置表名、字段类型、索引、外键关联
3. 定义模型专属的方法，如数据序列化、软删除、数据校验、关联查询

## rules

json格式的配置文件，定义一套用于校验测试用例的规则和约束条件。
评测模型生成的工单是否符合rules，是否是可用的。

## app.py

