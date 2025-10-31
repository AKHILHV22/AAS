const express = require('express');
const { pool } = require('../config/database');
const router = express.Router();

router.get('/', async (req, res) => {
  try {
    // Test database connection
    const client = await pool.connect();
    const dbResult = await client.query('SELECT version(), NOW() as current_time');
    client.release();

    res.json({ 
      status: 'OK', 
      message: 'AAS Backend is running',
      timestamp: new Date().toISOString(),
      database: {
        status: 'Connected',
        version: dbResult.rows[0].version,
        current_time: dbResult.rows[0].current_time
      },
      system: {
        node_version: process.version,
        platform: process.platform,
        memory: process.memoryUsage()
      }
    });
  } catch (error) {
    console.error('Health check failed:', error);
    res.status(503).json({ 
      status: 'ERROR', 
      message: 'Service unavailable',
      error: error.message
    });
  }
});

module.exports = router;