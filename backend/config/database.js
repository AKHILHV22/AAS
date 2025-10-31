const { Pool } = require('pg');
require('dotenv').config();

const pool = new Pool({
  host: process.env.DB_HOST || 'localhost',
  port: process.env.DB_PORT || 5432,
  database: process.env.DB_NAME || 'aas_database',
  user: process.env.DB_USER || 'postgres',
  password: process.env.DB_PASSWORD || 'password',
  max: 20,
  idleTimeoutMillis: 30000,
  connectionTimeoutMillis: 2000,
});

// Test database connection
pool.on('connect', () => {
  console.log('✅ Connected to PostgreSQL database');
});

pool.on('error', (err) => {
  console.error('❌ Database connection error:', err);
});

// Initialize database tables
const initializeDatabase = async () => {
  try {
    const client = await pool.connect();
    
    // Create tables if they don't exist
    await client.query(`
      -- Users table for authentication
      CREATE TABLE IF NOT EXISTS Users (
          id SERIAL PRIMARY KEY,
          username VARCHAR(50) UNIQUE NOT NULL,
          password_hash VARCHAR(255) NOT NULL,
          role VARCHAR(20) NOT NULL CHECK (role IN ('admin', 'hr_manager', 'hr_analyst')),
          is_active BOOLEAN DEFAULT TRUE,
          failed_login_attempts INTEGER DEFAULT 0,
          account_locked_until TIMESTAMP,
          created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
          updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
      );

      -- Employees table
      CREATE TABLE IF NOT EXISTS Employees (
          id SERIAL PRIMARY KEY,
          employee_id VARCHAR(20) UNIQUE,
          first_name VARCHAR(100) NOT NULL,
          last_name VARCHAR(100) NOT NULL,
          email VARCHAR(255) UNIQUE,
          department VARCHAR(100),
          job_role VARCHAR(100),
          salary DECIMAL(10,2),
          join_date DATE,
          employment_type VARCHAR(20) DEFAULT 'Full-time',
          status VARCHAR(20) DEFAULT 'Active' CHECK (status IN ('Active', 'Inactive')),
          last_promotion_date DATE,
          performance_rating INTEGER CHECK (performance_rating >= 1 AND performance_rating <= 5),
          created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
          updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
      );

      -- Attrition Events table
      CREATE TABLE IF NOT EXISTS AttritionEvents (
          id SERIAL PRIMARY KEY,
          employee_id INTEGER REFERENCES Employees(id) ON DELETE CASCADE,
          attrition_date DATE NOT NULL,
          type VARCHAR(20) NOT NULL CHECK (type IN ('Voluntary', 'Involuntary')),
          reason TEXT,
          exit_interview_notes TEXT,
          rehire_eligible BOOLEAN DEFAULT FALSE,
          created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
      );

      -- Risk Scores table
      CREATE TABLE IF NOT EXISTS RiskScores (
          id SERIAL PRIMARY KEY,
          employee_id INTEGER REFERENCES Employees(id) ON DELETE CASCADE,
          risk_score INTEGER CHECK (risk_score >= 0 AND risk_score <= 100),
          calculated_on TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
          factors JSONB,
          UNIQUE(employee_id, calculated_on)
      );

      -- Audit Logs table
      CREATE TABLE IF NOT EXISTS AuditLogs (
          id SERIAL PRIMARY KEY,
          user_id INTEGER REFERENCES Users(id),
          action_type VARCHAR(100) NOT NULL,
          resource_type VARCHAR(100),
          resource_id INTEGER,
          details JSONB,
          ip_address VARCHAR(45),
          user_agent TEXT,
          timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
      );

      -- System Configuration table
      CREATE TABLE IF NOT EXISTS SystemConfig (
          id SERIAL PRIMARY KEY,
          config_key VARCHAR(100) UNIQUE NOT NULL,
          config_value TEXT,
          description TEXT,
          updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
      );

      -- Email Alerts table
      CREATE TABLE IF NOT EXISTS EmailAlerts (
          id SERIAL PRIMARY KEY,
          employee_id INTEGER REFERENCES Employees(id),
          alert_type VARCHAR(50) NOT NULL,
          risk_score INTEGER,
          sent_to VARCHAR(255),
          sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
          status VARCHAR(20) DEFAULT 'sent'
      );
    `);

    // Create indexes for performance
    await client.query(`
      CREATE INDEX IF NOT EXISTS idx_employees_department ON Employees(department);
      CREATE INDEX IF NOT EXISTS idx_employees_status ON Employees(status);
      CREATE INDEX IF NOT EXISTS idx_employees_email ON Employees(email);
      CREATE INDEX IF NOT EXISTS idx_attrition_events_date ON AttritionEvents(attrition_date);
      CREATE INDEX IF NOT EXISTS idx_attrition_events_type ON AttritionEvents(type);
      CREATE INDEX IF NOT EXISTS idx_risk_scores_score ON RiskScores(risk_score);
      CREATE INDEX IF NOT EXISTS idx_risk_scores_calculated ON RiskScores(calculated_on);
      CREATE INDEX IF NOT EXISTS idx_audit_logs_timestamp ON AuditLogs(timestamp);
      CREATE INDEX IF NOT EXISTS idx_audit_logs_user_id ON AuditLogs(user_id);
      CREATE INDEX IF NOT EXISTS idx_audit_logs_action ON AuditLogs(action_type);
    `);

    // Insert default data
    await client.query(`
      -- Insert default admin user (password: admin123)
      INSERT INTO Users (username, password_hash, role) 
      VALUES ('admin', '$2a$10$8K1p/a0dRTlR0.2Z8K0.2eK0.2Z8K0.2eK0.2Z8K0.2eK0.2Z8K0.2eK', 'admin')
      ON CONFLICT (username) DO NOTHING;

      -- Insert default HR users
      INSERT INTO Users (username, password_hash, role) 
      VALUES 
        ('hr_manager', '$2a$10$8K1p/a0dRTlR0.2Z8K0.2eK0.2Z8K0.2eK0.2Z8K0.2eK0.2Z8K0.2eK', 'hr_manager'),
        ('hr_analyst', '$2a$10$8K1p/a0dRTlR0.2Z8K0.2eK0.2Z8K0.2eK0.2Z8K0.2eK0.2Z8K0.2eK', 'hr_analyst')
      ON CONFLICT (username) DO NOTHING;

      -- Insert default configuration
      INSERT INTO SystemConfig (config_key, config_value, description) 
      VALUES
        ('risk_threshold', '75', 'Default risk score threshold for alerts'),
        ('session_timeout_minutes', '15', 'User session timeout in minutes'),
        ('max_login_attempts', '5', 'Maximum failed login attempts before lockout'),
        ('company_name', 'PES University', 'Organization name for reports'),
        ('data_retention_years', '7', 'Years to retain audit logs')
      ON CONFLICT (config_key) DO NOTHING;
    `);

    console.log('✅ Database schema initialized successfully');
    client.release();
  } catch (error) {
    console.error('❌ Error initializing database:', error);
    throw error;
  }
};

module.exports = {
  pool,
  initializeDatabase
};