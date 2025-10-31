const express = require('express');
const cors = require('cors');
const helmet = require('helmet');
const rateLimit = require('express-rate-limit');
require('dotenv').config();

const { initializeDatabase } = require('./config/database');

const app = express();

// Security middleware
app.use(helmet());
app.use(cors());
app.use(express.json({ limit: '10mb' }));

// Rate limiting - stricter for auth endpoints
const generalLimiter = rateLimit({
  windowMs: 15 * 60 * 1000,
  max: 100
});

const authLimiter = rateLimit({
  windowMs: 15 * 60 * 1000,
  max: 5, // Lower limit for auth endpoints
  message: {
    error: 'Too many login attempts',
    message: 'Please try again after 15 minutes'
  }
});

app.use(generalLimiter);
app.use('/api/auth/login', authLimiter);

// Routes
app.use('/api/health', require('./routes/health'));
app.use('/api/database', require('./routes/database'));
app.use('/api/auth', require('./routes/auth')); // Add auth routes

// Basic route
app.get('/', (req, res) => {
  res.json({ 
    message: '🏢 AAS - Attrition Analysis System API',
    version: '1.0.0',
    status: 'Running',
    timestamp: new Date().toISOString()
  });
});

// Error handling middleware
app.use((err, req, res, next) => {
  console.error(err.stack);
  res.status(500).json({ 
    error: 'Something went wrong!',
    message: process.env.NODE_ENV === 'development' ? err.message : 'Internal server error'
  });
});

// 404 handler
app.use('*', (req, res) => {
  res.status(404).json({ error: 'Route not found' });
});

const PORT = process.env.PORT || 5000;

// Initialize database and start server
initializeDatabase()
  .then(() => {
    app.listen(PORT, () => {
      console.log(`🚀 AAS Backend running on port ${PORT}`);
      console.log(`📊 Database initialized and ready`);
      console.log(`🔐 Authentication system active`);
      console.log(`🔗 Health check: http://localhost:${PORT}/api/health`);
      console.log(`🔑 Auth endpoints: http://localhost:${PORT}/api/auth`);
    });
  })
  .catch(error => {
    console.error('❌ Failed to start server:', error);
    process.exit(1);
  });

module.exports = app;