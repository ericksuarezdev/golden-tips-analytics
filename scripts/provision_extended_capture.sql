CREATE TABLE public.golden_competition_editions (
 source text NOT NULL CHECK(source='wikidata'), entity text NOT NULL,
 sport text NOT NULL CHECK(sport IN ('tennis','table_tennis')),
 series text NOT NULL, starts date NOT NULL, ends date NOT NULL CHECK(ends>=starts),
 license text NOT NULL CHECK(license='CC0-1.0'), observed_at timestamptz NOT NULL,
 PRIMARY KEY(source,entity,starts,ends)
);
CREATE TABLE public.golden_capture_runs (
 sport text NOT NULL, source text NOT NULL, observed_at timestamptz NOT NULL,
 state text NOT NULL, eligible integer NOT NULL CHECK(eligible>=0),
 inserted integer NOT NULL CHECK(inserted>=0), PRIMARY KEY(sport,source,observed_at)
);
