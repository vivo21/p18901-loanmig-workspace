# 来源、许可证与数据授权

全部代码为本任务独立编写的迁移题包；依赖通过各自 PyPI / npm 官方包安装，未复制第三方业务源码。
馆藏、读者、借阅与罚金数据全部由 `SEED=20261229` 合成，无真实读者、联系方式、借阅流水或客户数据。
合成数据可在本仓库许可证范围内用于训练、评测、改写与再分发。

| 组件 | 版本 | 许可证 |
|---|---|---|
| Flask | 2.3.3 | BSD-3-Clause |
| Werkzeug | 2.3.7 | BSD-3-Clause |
| Jinja2 | 3.1.4 | BSD-3-Clause |
| SQLAlchemy | 1.4.54 / 2.0.41 | MIT |
| psycopg2-binary | 2.9.10 | LGPL-3.0 with exceptions |
| FastAPI | 0.115.14 | MIT |
| Uvicorn | 0.35.0 | BSD-3-Clause |
| Starlette | 0.46.2 | BSD-3-Clause |
| Pydantic | 2.11.7 | MIT |
| React / React DOM | 18.3.1 | MIT |
| Vite | 5.4.11 | MIT |
| TypeScript | 5.7.2 | Apache-2.0 |
| pytest | 8.4.1 | MIT |
| httpx | 0.28.1 | BSD-3-Clause |
| Vitest | 2.1.8 | MIT |
| jsdom | 25.0.1 | MIT |
| Testing Library | 16.1.0 | MIT |

PostgreSQL 17.6 是外部数据库服务，不随仓库分发。上述许可证均为宽松开源许可证；
分发与训练时保留各依赖包自带的版权与许可证声明即可。
