const express = require('express');
const bcrypt = require('bcryptjs');
const jwt = require('jsonwebtoken');
const User = require('../models/User');
const AuditLog = require('../models/AuditLog');
const { authenticateToken } = require('../middleware/auth');
const router = express.Router();

// Login endpoint
router.post('/login', async (req, res) => {
  const { username, password } = req.body;

  // Input validation
  if (!username || !password) {
    return res.status(400).json({
      error: 'Validation failed',
      message: 'Username and password are required'
    });
  }

  try {
    // Check if user exists
    const user = await User.findByUsername(username);
    
    if (!user) {
      // Log failed login attempt
      await AuditLog.create({
        user_id: null,
        action_type: 'LOGIN_FAILED',
        resource_type: 'User',
        details: { username, reason: 'User not found' },
        ip_address: req.ip,
        user_agent: req.get('User-Agent')
      });

      return res.status(401).json({
        error: 'Authentication failed',
        message: 'Invalid username or password'
      });
    }

    // Check if account is locked
    if (user.account_locked_until && new Date() < user.account_locked_until) {
      return res.status(423).json({
        error: 'Account locked',
        message: 'Account is temporarily locked due to multiple failed login attempts',
        locked_until: user.account_locked_until
      });
    }

    // Check if user is active
    if (!user.is_active) {
      return res.status(401).json({
        error: 'Account disabled',
        message: 'Your account has been disabled'
      });
    }

    // Verify password
    const isPasswordValid = await bcrypt.compare(password, user.password_hash);
    
    if (!isPasswordValid) {
      // Increment failed login attempts
      const newAttempts = user.failed_login_attempts + 1;
      let lockedUntil = null;
      
      // Lock account after 5 failed attempts for 30 minutes
      if (newAttempts >= 5) {
        lockedUntil = new Date(Date.now() + 30 * 60 * 1000); // 30 minutes
      }
      
      await User.updateLoginAttempts(username, newAttempts, lockedUntil);

      // Log failed attempt
      await AuditLog.create({
        user_id: user.id,
        action_type: 'LOGIN_FAILED',
        resource_type: 'User',
        details: { 
          username, 
          failed_attempts: newAttempts,
          locked: !!lockedUntil 
        },
        ip_address: req.ip,
        user_agent: req.get('User-Agent')
      });

      if (lockedUntil) {
        return res.status(423).json({
          error: 'Account locked',
          message: 'Too many failed login attempts. Account locked for 30 minutes.',
          locked_until: lockedUntil
        });
      }

      return res.status(401).json({
        error: 'Authentication failed',
        message: 'Invalid username or password',
        remaining_attempts: 5 - newAttempts
      });
    }

    // Reset login attempts on successful login
    await User.resetLoginAttempts(username);

    // Generate JWT token
    const token = jwt.sign(
      { 
        userId: user.id, 
        username: user.username, 
        role: user.role 
      },
      process.env.JWT_SECRET,
      { expiresIn: process.env.JWT_EXPIRES_IN || '24h' }
    );

    // Log successful login
    await AuditLog.create({
      user_id: user.id,
      action_type: 'LOGIN_SUCCESS',
      resource_type: 'User',
      details: { username, role: user.role },
      ip_address: req.ip,
      user_agent: req.get('User-Agent')
    });

    res.json({
      message: 'Login successful',
      token,
      user: {
        id: user.id,
        username: user.username,
        role: user.role
      }
    });

  } catch (error) {
    console.error('Login error:', error);
    res.status(500).json({
      error: 'Login failed',
      message: 'An error occurred during login'
    });
  }
});

// Logout endpoint (client-side token invalidation)
router.post('/logout', authenticateToken, async (req, res) => {
  try {
    // Log logout action
    await AuditLog.create({
      user_id: req.user.id,
      action_type: 'LOGOUT',
      resource_type: 'User',
      details: { username: req.user.username },
      ip_address: req.ip,
      user_agent: req.get('User-Agent')
    });

    res.json({
      message: 'Logout successful'
    });
  } catch (error) {
    console.error('Logout error:', error);
    res.status(500).json({
      error: 'Logout failed',
      message: 'An error occurred during logout'
    });
  }
});

// Verify token endpoint
router.get('/verify', authenticateToken, (req, res) => {
  res.json({
    valid: true,
    user: req.user
  });
});

// Get current user profile
router.get('/profile', authenticateToken, async (req, res) => {
  try {
    const user = await User.findByUsername(req.user.username);
    
    if (!user) {
      return res.status(404).json({
        error: 'User not found',
        message: 'User profile not found'
      });
    }

    res.json({
      user: {
        id: user.id,
        username: user.username,
        role: user.role,
        created_at: user.created_at
      }
    });
  } catch (error) {
    console.error('Profile error:', error);
    res.status(500).json({
      error: 'Profile retrieval failed',
      message: 'An error occurred while fetching profile'
    });
  }
});

module.exports = router;