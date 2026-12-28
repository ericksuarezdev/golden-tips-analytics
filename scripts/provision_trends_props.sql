-- Private narrow projection for Golden Trends — never grant SELECT on the underlying insert-only journal.
CREATE OR REPLACE VIEW golden_trends_current_props_v1 AS
 SELECT event_id, observed_at, start_time, home_team, away_team, metric, player, line,
        payload::jsonb->>'oldest' AS oldest,
        (payload::jsonb->>'book_count')::integer AS book_count,
        (payload::jsonb->>'over_price')::double precision AS over_price,
        (payload::jsonb->>'under_price')::double precision AS under_price
 FROM golden_player_prop_observations
 WHERE source='the-odds-api' AND observed_at::timestamptz >= CURRENT_TIMESTAMP - INTERVAL '12 hours'
   AND observed_at::timestamptz <= CURRENT_TIMESTAMP
   AND start_time::timestamptz > CURRENT_TIMESTAMP
   AND start_time::timestamptz <= CURRENT_TIMESTAMP + INTERVAL '2 days'
   AND payload::jsonb->>'metric'=metric AND payload::jsonb->>'player'=player
   AND (payload::jsonb->>'line')::double precision=line;
GRANT SELECT ON golden_trends_current_props_v1 TO golden_jornada;
