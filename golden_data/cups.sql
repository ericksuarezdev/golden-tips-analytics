CREATE TABLE public.golden_cups (
    edition text NOT NULL,
    played date NOT NULL,
    home text NOT NULL,
    away text NOT NULL,
    hg smallint NOT NULL CHECK (hg BETWEEN 0 AND 30),
    ag smallint NOT NULL CHECK (ag BETWEEN 0 AND 30),
    awarded boolean NOT NULL,
    imported_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (edition,played,home,away),
    CHECK (home <> away)
);
CREATE TABLE public.golden_cup_checks (
    edition text PRIMARY KEY,
    attempted timestamptz NOT NULL DEFAULT now(),
    succeeded timestamptz
);
GRANT SELECT, INSERT ON public.golden_cups TO golden_jornada;
GRANT SELECT, INSERT, UPDATE ON public.golden_cup_checks TO golden_jornada;