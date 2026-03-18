-- Create namespaces table
CREATE TABLE namespaces (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL UNIQUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Create prompts table
CREATE TABLE prompts (
    id SERIAL PRIMARY KEY,
    namespace_id INTEGER NOT NULL,
    name VARCHAR(255) NOT NULL,
    description TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (namespace_id) REFERENCES namespaces(id) ON DELETE CASCADE,
    UNIQUE(namespace_id, name)
);

-- Create prompt versions table with semantic versioning
CREATE TABLE prompt_versions (
    id SERIAL PRIMARY KEY,
    prompt_id INTEGER NOT NULL,
    namespace_id INTEGER NOT NULL,
    version VARCHAR(50) NOT NULL,
    content TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_by VARCHAR(255) DEFAULT 'system',
    FOREIGN KEY (prompt_id) REFERENCES prompts(id) ON DELETE CASCADE,
    FOREIGN KEY (namespace_id) REFERENCES namespaces(id),
    UNIQUE(prompt_id, version)
);

-- Create active version table (tracks which version is active)
CREATE TABLE active_versions (
    id SERIAL PRIMARY KEY,
    prompt_id INTEGER NOT NULL,
    version_id INTEGER NOT NULL,
    activated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    activated_by VARCHAR(255) DEFAULT 'system',
    FOREIGN KEY (prompt_id) REFERENCES prompts(id) ON DELETE CASCADE,
    FOREIGN KEY (version_id) REFERENCES prompt_versions(id) ON DELETE CASCADE,
    UNIQUE(prompt_id)
);

-- Create tenant pin table (for per-tenant version pinning)
CREATE TABLE tenant_version_pins (
    id SERIAL PRIMARY KEY,
    tenant_id VARCHAR(255) NOT NULL,
    prompt_id INTEGER NOT NULL,
    version_id INTEGER NOT NULL,
    pinned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    pinned_by VARCHAR(255) DEFAULT 'system',
    FOREIGN KEY (prompt_id) REFERENCES prompts(id) ON DELETE CASCADE,
    FOREIGN KEY (version_id) REFERENCES prompt_versions(id) ON DELETE CASCADE,
    UNIQUE(tenant_id, prompt_id)
);

-- Create audit log table
CREATE TABLE audit_log (
    id SERIAL PRIMARY KEY,
    action VARCHAR(50) NOT NULL,
    resource_type VARCHAR(50) NOT NULL,
    resource_id INTEGER,
    tenant_id VARCHAR(255),
    version VARCHAR(50),
    details JSONB,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_by VARCHAR(255) DEFAULT 'system'
);

-- Create indexes for better query performance
CREATE INDEX idx_prompts_namespace_name ON prompts(namespace_id, name);
CREATE INDEX idx_prompt_versions_prompt_id ON prompt_versions(prompt_id);
CREATE INDEX idx_active_versions_prompt_id ON active_versions(prompt_id);
CREATE INDEX idx_tenant_pins_tenant_id ON tenant_version_pins(tenant_id);
CREATE INDEX idx_audit_log_created_at ON audit_log(created_at);
CREATE INDEX idx_audit_log_resource ON audit_log(resource_type, resource_id);

-- Insert sample data
INSERT INTO namespaces (name) VALUES 
('customer_service'), 
('email'), 
('chat');

INSERT INTO prompts (namespace_id, name, description) 
VALUES 
  (1, 'greeting', 'Initial greeting prompt for customer service'),
  (2, 'subject_gen', 'Generate email subjects'),
  (3, 'response', 'Generate chat responses');

INSERT INTO prompt_versions (prompt_id, version, content, created_by)
VALUES
  (1, '1.0.0', 'Hello! Welcome to our customer service. How can I help you today?', 'admin'),
  (1, '1.1.0', 'Hello! Welcome. How may I assist you today?', 'admin'),
  (2, '1.0.0', 'Please provide a subject for your email', 'admin'),
  (3, '1.0.0', 'I understand. Let me help you with that.', 'admin');

-- Set active versions
INSERT INTO active_versions (prompt_id, version_id)
VALUES
  (1, 2),
  (2, 3),
  (3, 4);

-- Insert audit log entries
INSERT INTO audit_log (action, resource_type, resource_id, version, details, created_by)
VALUES
  ('CREATE', 'PROMPT', 1, '1.0.0', '{"namespace":"customer_service","name":"greeting"}', 'admin'),
  ('VERSION_CREATE', 'PROMPT', 1, '1.1.0', '{"description":"Updated greeting"}', 'admin'),
  ('ACTIVATE', 'PROMPT', 1, '1.1.0', '{"previous_version":"1.0.0"}', 'admin');
