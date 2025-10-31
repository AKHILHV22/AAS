const { pool } = require('../config/database');

const databaseHealthCheck = async (req, res, next) => {
  try {
    const client = await pool.connect();
    await client.query('SELECT 1');
    client.release();
    next();
  } catch (error) {
    console.error('Database health check failed:', error);
    res.status(503).json({
      error: 'Database unavailable',
      message: 'Unable to connect to database'
    });
  }
};

module.exports = {
  databaseHealthCheck
};