-- M0 初始化：扩展、测试库、中文分词配置（pg_jieba 存在时才建）
CREATE EXTENSION IF NOT EXISTS vector;

CREATE DATABASE fhk_test OWNER fhk;

\c fhk
CREATE EXTENSION IF NOT EXISTS vector;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_available_extensions WHERE name = 'jieba') THEN
        CREATE EXTENSION IF NOT EXISTS jieba;
        IF NOT EXISTS (SELECT 1 FROM pg_ts_config WHERE cfgname = 'fhk_zh') THEN
            CREATE TEXT SEARCH CONFIGURATION fhk_zh (PARSER = jieba);
        END IF;
    ELSE
        RAISE NOTICE 'pg_jieba 未安装：M1 中文全文检索前需使用 infra/postgres/Dockerfile 自建镜像';
    END IF;
END $$;

\c fhk_test
CREATE EXTENSION IF NOT EXISTS vector;
