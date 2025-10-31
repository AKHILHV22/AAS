const express = require('express');
const { pool } = require('../config/database');
const router = express.Router();

// Database health check endpoint
router.get('/health', async (req, res) => {
  try {
    const client = await pool.connect();
    const result = await client.query('SELECT version(), NOW() as current_time');
    client.release();

    res.json({
      status: 'OK',
      database: 'PostgreSQL',
      version: result.rows[0].version,
      current_time: result.rows[0].current_time,
      message: 'Database connection is healthy'
    });
  } catch (error) {
    console.error('Database health check failed:', error);
    res.status(503).json({
      status: 'ERROR',
      error: 'Database connection failed',
      message: error.message
    });
  }
});

// Database schema info endpoint
router.get('/schema', async (req, res) => {
  try {
    const client = await pool.connect();
    
    // Get table information
    const tablesQuery = `
      SELECT 
        table_name,
        table_type
      FROM information_schema.tables 
      WHERE table_schema = 'public'
      ORDER BY table_name
    `;
    
    const tablesResult = await client.query(tablesQuery);
    
    // Get row counts for each table
    const tableCounts = {};
    for (const table of tablesResult.rows) {
      const countResult = await client.query(`SELECT COUNT(*) FROM ${table.table_name}`);
      tableCounts[table.table_name] = parseInt(countResult.rows[0].count);
    }
    
    client.release();

    res.json({
      tables: tablesResult.rows,
      row_counts: tableCounts,
      total_tables: tablesResult.rows.length
    });
  } catch (error) {
    console.error('Schema info failed:', error);
    res.status(500).json({
      error: 'Failed to get schema information',
      message: error.message
    });
  }
});

module.exports = router;