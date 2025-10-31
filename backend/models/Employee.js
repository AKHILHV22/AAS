const { pool } = require('../config/database');

class Employee {
  static async create(employeeData) {
    const {
      employee_id,
      first_name,
      last_name,
      email,
      department,
      job_role,
      salary,
      join_date,
      employment_type = 'Full-time',
      status = 'Active'
    } = employeeData;

    const query = `
      INSERT INTO Employees (
        employee_id, first_name, last_name, email, department, 
        job_role, salary, join_date, employment_type, status
      ) 
      VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
      RETURNING *
    `;

    const result = await pool.query(query, [
      employee_id, first_name, last_name, email, department,
      job_role, salary, join_date, employment_type, status
    ]);

    return result.rows[0];
  }

  static async findAll() {
    const query = `
      SELECT 
        id, employee_id, first_name, last_name, email, 
        department, job_role, salary, join_date, 
        employment_type, status, created_at
      FROM Employees 
      ORDER BY first_name, last_name
    `;
    const result = await pool.query(query);
    return result.rows;
  }

  static async findById(id) {
    const query = 'SELECT * FROM Employees WHERE id = $1';
    const result = await pool.query(query, [id]);
    return result.rows[0];
  }

  static async update(id, employeeData) {
    const fields = [];
    const values = [];
    let paramCount = 1;

    for (const [key, value] of Object.entries(employeeData)) {
      fields.push(`${key} = $${paramCount}`);
      values.push(value);
      paramCount++;
    }

    fields.push('updated_at = CURRENT_TIMESTAMP');
    values.push(id);

    const query = `UPDATE Employees SET ${fields.join(', ')} WHERE id = $${paramCount} RETURNING *`;
    const result = await pool.query(query, values);
    return result.rows[0];
  }

  static async getActiveCount() {
    const query = 'SELECT COUNT(*) FROM Employees WHERE status = $1';
    const result = await pool.query(query, ['Active']);
    return parseInt(result.rows[0].count);
  }

  static async getByDepartment(department) {
    const query = 'SELECT * FROM Employees WHERE department = $1 AND status = $2';
    const result = await pool.query(query, [department, 'Active']);
    return result.rows;
  }
}

module.exports = Employee;