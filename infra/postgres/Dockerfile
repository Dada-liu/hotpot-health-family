# 可选镜像：在 pgvector 基础上编译 pg_jieba，用于中文全文检索（M1 起需要）。
# 用法：docker compose 的 db 服务改为 build 本文件，或
#   docker build -f infra/postgres/Dockerfile -t fhk/postgres:16-jieba .
FROM pgvector/pgvector:pg16

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      build-essential git postgresql-server-dev-16 ca-certificates \
 && rm -rf /var/lib/apt/lists/*

RUN git clone --depth 1 https://github.com/jaiminpan/pg_jieba.git /tmp/pg_jieba \
 && cd /tmp/pg_jieba \
 && make && make install \
 && mkdir -p /usr/share/postgresql/16/tsearch_data \
 && cp -r dict.utf8 /usr/share/postgresql/16/tsearch_data/ 2>/dev/null || true

RUN rm -rf /tmp/pg_jieba
