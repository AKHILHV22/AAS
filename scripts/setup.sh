#!/bin/bash
echo "🚀 Setting up AAS Development Environment..."

echo "📦 Installing backend dependencies..."
cd backend && npm install && cd ..

echo "📦 Installing frontend dependencies..."
cd frontend && npm install && cd ..

echo "✅ Setup complete!"
echo "👉 Run backend: cd backend && npm run dev"
echo "👉 Run frontend: cd frontend && npm run dev"