const { pool } = require('../config/database');
const bcrypt = require('bcryptjs');

class User {
  static async findByUsername(username) {
    const query = `
      SELECT id, username, password_hash, role, is_active, failed_login_attempts, account_locked_until, created_at
      FROM Users 
      WHERE username = $1
    `;
    const result = await pool.query(query, [username]);
    return result.rows[0];
  }

  static async updateLoginAttempts(username, attempts, lockedUntil = null) {
    const query = `
      UPDATE Users 
      SET failed_login_attempts = $1, account_locked_until = $2, updated_at = CURRENT_TIMESTAMP
      WHERE username = $3
    `;
    await pool.query(query, [attempts, lockedUntil, username]);
  }

  static async resetLoginAttempts(username) {
    const query = `
      UPDATE Users 
      SET failed_login_attempts = 0, account_locked_until = NULL, updated_at = CURRENT_TIMESTAMP
      WHERE username = $1
    `;
    await pool.query(query, [username]);
  }

  static async create(userData) {
    const { username, password, role } = userData;
    
    // Hash password before storing
    const saltRounds = 10;
    const password_hash = await bcrypt.hash(password, saltRounds);
    
    const query = `
      INSERT INTO Users (username, password_hash, role) 
      VALUES ($1, $2, $3) 
      RETURNING id, username, role, created_at
    `;
    const result = await pool.query(query, [username, password_hash, role]);
    return result.rows[0];
  }

  static async findAll() {
    const query = `
      SELECT id, username, role, is_active, created_at
      FROM Users 
      ORDER BY created_at DESC
    `;
    const result = await pool.query(query);
    return result.rows;
  }

  static async updatePassword(userId, newPassword) {
    const saltRounds = 10;
    const password_hash = await bcrypt.hash(newPassword, saltRounds);
    
    const query = `
      UPDATE Users 
      SET password_hash = $1, updated_at = CURRENT_TIMESTAMP
      WHERE id = $2
      RETURNING id, username
    `;
    const result = await pool.query(query, [password_hash, userId]);
    return result.rows[0];
  }
}

module.exports = User;