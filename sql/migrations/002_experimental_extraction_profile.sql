ALTER TABLE extraction_profiles DROP CONSTRAINT extraction_profiles_kind_check;
ALTER TABLE extraction_profiles ADD CONSTRAINT extraction_profiles_kind_check
    CHECK (kind IN ('fixture', 'experimental', 'production'));
