-- v1.0.4: los parámetros de la empresa dejan de nombrar a DUNIS (pedido de Fernando, 2026-12-10).
-- Solo cambia el nombre de la empresa y las carpetas; dirección y teléfono se corrigen desde Parámetros.
-- Se puede correr más de una vez.
UPDATE gestor.param
   SET p_empre = CASE WHEN p_empre ILIKE '%DUNIS%' THEN 'CLS MOTORES' ELSE p_empre END,
       camino  = replace(replace(camino,  'DUNIS', 'CLS MOTORES'), 'dunis', 'CLS MOTORES'),
       camino1 = replace(replace(camino1, 'DUNIS', 'CLS MOTORES'), 'dunis', 'CLS MOTORES');
