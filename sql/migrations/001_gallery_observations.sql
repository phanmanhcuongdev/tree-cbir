CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE extraction_profiles (
    profile_id text PRIMARY KEY,
    name text NOT NULL,
    revision text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('fixture', 'production')),
    component_versions jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE manifests (
    manifest_id text PRIMARY KEY,
    manifest_sha256 char(64) NOT NULL CHECK (manifest_sha256 ~ '^[0-9a-f]{64}$'),
    image_count integer NOT NULL CHECK (image_count > 0),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE image_assets (
    image_id text PRIMARY KEY,
    source_sha256 char(64) NOT NULL CHECK (source_sha256 ~ '^[0-9a-f]{64}$'),
    standardized_sha256 char(64) NOT NULL CHECK (standardized_sha256 ~ '^[0-9a-f]{64}$'),
    width integer NOT NULL CHECK (width = 768),
    height integer NOT NULL CHECK (height = 1024),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE manifest_images (
    manifest_id text NOT NULL REFERENCES manifests(manifest_id),
    image_id text NOT NULL REFERENCES image_assets(image_id),
    local_path text NOT NULL,
    split text NOT NULL CHECK (length(split) > 0),
    PRIMARY KEY (manifest_id, image_id)
);

CREATE TABLE normalization_fits (
    fit_id text PRIMARY KEY,
    feature_profile_id text NOT NULL REFERENCES extraction_profiles(profile_id),
    fit_manifest_id text NOT NULL REFERENCES manifests(manifest_id),
    minimum double precision[] NOT NULL CHECK (cardinality(minimum) = 38),
    maximum double precision[] NOT NULL CHECK (cardinality(maximum) = 38),
    valid_counts bigint[] NOT NULL CHECK (cardinality(valid_counts) = 38),
    active_dimensions boolean[] NOT NULL CHECK (cardinality(active_dimensions) = 38),
    clip_out_of_range boolean NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE feature_observations (
    manifest_id text NOT NULL,
    image_id text NOT NULL,
    profile_id text NOT NULL REFERENCES extraction_profiles(profile_id),
    fit_id text NOT NULL REFERENCES normalization_fits(fit_id),
    raw_values vector(38) NOT NULL,
    normalized_values vector(38) NOT NULL,
    validity boolean[] NOT NULL CHECK (cardinality(validity) = 38),
    group_values jsonb NOT NULL,
    component_states jsonb NOT NULL,
    diagnostics jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (manifest_id, image_id, profile_id),
    FOREIGN KEY (manifest_id, image_id)
        REFERENCES manifest_images(manifest_id, image_id)
);

CREATE INDEX feature_observations_profile_fit_idx
    ON feature_observations(profile_id, fit_id);
