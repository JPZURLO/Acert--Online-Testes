-- Migration 024: Persistência do Editor Visual do Site (rascunhos)
-- Compatível com o ambiente local e produção. Não publica conteúdo no site público.

CREATE TABLE IF NOT EXISTS site_editor_drafts (
    id TINYINT NOT NULL PRIMARY KEY,          -- Singleton: sempre id = 1
    document_json LONGTEXT NOT NULL,          -- Documento institucional validado (JSON canônico)
    document_sha256 CHAR(64) NOT NULL,        -- SHA-256 do document_json
    version INT NOT NULL DEFAULT 1,           -- Versão sequencial do rascunho
    updated_by BIGINT NULL,                   -- admin_id do último salvamento
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_site_editor_drafts_updated (updated_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS site_editor_draft_versions (
    id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    version INT NOT NULL,                     -- Número da versão do rascunho
    operation VARCHAR(40) NOT NULL,           -- create | update | restore (futuro)
    document_json LONGTEXT NOT NULL,
    document_sha256 CHAR(64) NOT NULL,
    admin_id BIGINT NULL,                     -- Admin que realizou a operação
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_site_editor_draft_version (version),
    INDEX idx_site_editor_versions_admin (admin_id),
    INDEX idx_site_editor_versions_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
