-- Actualización para bases migradas antes de la etapa 6 (se puede correr más de una vez).
-- Los permisos de horas, recorrida y cobros estaban fijos por nombre de usuario en GESTOR.
SET search_path = gestor;
ALTER TABLE usuarios
    ADD COLUMN IF NOT EXISTS u_horas boolean NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS u_recorrida boolean NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS u_cobros boolean NOT NULL DEFAULT false;
UPDATE usuarios SET u_horas = true WHERE usuario IN ('SUPERVISOR', 'THENET', 'TALLER');
UPDATE usuarios SET u_recorrida = true, u_cobros = true WHERE usuario IN ('SUPERVISOR', 'THENET');
