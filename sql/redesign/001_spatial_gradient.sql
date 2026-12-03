CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE tree_cbir_redesign.gallery (
    gallery_id text PRIMARY KEY,
    manifest_sha256 text NOT NULL CHECK (manifest_sha256 ~ '^[0-9a-f]{64}$'),
    feature_schema text NOT NULL,
    extractor text NOT NULL,
    normalization text NOT NULL,
    ranking text NOT NULL,
    image_count integer NOT NULL CHECK (image_count > 0),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE tree_cbir_redesign.observation (
    gallery_id text NOT NULL REFERENCES tree_cbir_redesign.gallery(gallery_id),
    image_id text NOT NULL,
    source_sha256 text NOT NULL CHECK (source_sha256 ~ '^[0-9a-f]{64}$'),
    standardized_sha256 text NOT NULL CHECK (standardized_sha256 ~ '^[0-9a-f]{64}$'),
    local_path text NOT NULL CHECK (local_path <> ''),
    descriptor vector(108) NOT NULL,
    usable boolean NOT NULL,
    diagnostics jsonb NOT NULL,
    PRIMARY KEY (gallery_id, image_id),
    UNIQUE (gallery_id, standardized_sha256)
);
