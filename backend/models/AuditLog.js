const { pool } = require('../config/database');

class AuditLog {
  static async create(logData) {
    const {
      user_id,
      action_type,
      resource_type,
      resource_id,
      details,
      ip_address,
      user_agent
    } = logData;

    const query = `
      INSERT INTO AuditLogs (
        user_id, action_type, resource_type, resource_id, 
        details, ip_address, user_agent
      ) 
      VALUES ($1, $2, $3, $4, $5, $6, $7)
      RETURNING *
    `;

    const result = await pool.query(query, [
      user_id, action_type, resource_type, resource_id,
      details, ip_address, user_agent
    ]);

    return result.rows[0];
  }

  static async findAll(limit = 100) {
    const query = `
      SELECT 
        al.*,
        u.username
      FROM AuditLogs al
      LEFT JOIN Users u ON al.user_id = u.id
      ORDER BY al.timestamp DESC
      LIMIT $1
    `;
    const result = await pool.query(query, [limit]);
    return result.rows;
  }

  static async findByUser(userId, limit = 50) {
    const query = `
      SELECT * FROM AuditLogs 
      WHERE user_id = $1 
      ORDER BY timestamp DESC 
      LIMIT $2
    `;
    const result = await pool.query(query, [userId, limit]);
    return result.rows;
  }
}

module.exports = AuditLog;