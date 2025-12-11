# UCSD Traffic Simulation

Simulate car traffic and parking at UCSD campus with predictions that feedback into the simulation.

## Features

- **Traffic Simulation**: SUMO-based microscopic traffic simulation
- **Parking Prediction**: Prophet-based time-series forecasting
- **Interactive Map**: Leaflet-based visualization with real-time updates
- **Controls**: Play/pause, speed control, day/hour selection

## Quick Start

### Prerequisites

- Docker and Docker Compose
- Node.js 18+ (for local frontend development)
- Python 3.11+ (for local backend development)

### Running with Docker

```bash
# Start all services
docker-compose up -d

# View logs
docker-compose logs -f

# Stop services
docker-compose down
```

Access the application:
- Frontend: http://localhost:3000
- Backend API: http://localhost:8000
- API Docs: http://localhost:8000/docs

### Local Development

#### Backend

```bash
cd backend

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Extract road network (requires SUMO)
python network/extract_network.py

# Run backend
uvicorn app.main:app --reload
```

#### Frontend

```bash
cd frontend

# Install dependencies
npm install

# Run development server
npm run dev
```

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        FRONTEND (React)                         │
│  Leaflet Map  │  Control Panel  │  Time Slider  │  Parking     │
└───────────────────────────────────┬─────────────────────────────┘
                                    │ WebSocket + REST
                                    ▼
┌─────────────────────────────────────────────────────────────────┐
│                     BACKEND (FastAPI)                           │
│  REST API  │  WebSocket Manager  │  Simulation Controller      │
│                                                                 │
│  ┌─────────────────┐    ┌──────────────────┐                   │
│  │  SUMO Engine    │    │ Prediction Engine │                   │
│  │  (TraCI API)    │    │ (Prophet Model)   │                   │
│  └─────────────────┘    └──────────────────┘                   │
└─────────────────────────────────────────────────────────────────┘
                                    │
┌─────────────────────────────────────────────────────────────────┐
│                         DATA LAYER                              │
│  PostgreSQL + TimescaleDB  │  Redis  │  File Storage           │
└─────────────────────────────────────────────────────────────────┘
```

## Project Structure

```
traffic-sim-ucsd/
├── backend/
│   ├── app/
│   │   ├── api/              # REST endpoints & WebSocket
│   │   ├── core/             # Config, database
│   │   ├── simulation/       # SUMO integration
│   │   └── prediction/       # Prophet models
│   ├── network/              # SUMO network files
│   └── scripts/              # Utility scripts
├── frontend/
│   ├── src/
│   │   ├── components/       # React components
│   │   ├── hooks/            # Custom hooks
│   │   ├── stores/           # Zustand state
│   │   └── services/         # API clients
│   └── public/
└── docker-compose.yml
```

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/health` | GET | Health check |
| `/api/v1/parking/lots` | GET | List parking lots |
| `/api/v1/simulation/status` | GET | Get simulation status |
| `/api/v1/simulation/control` | POST | Control simulation (play/pause/stop) |
| `/ws/simulation` | WS | Real-time vehicle updates |

## Data Sources

- **Road Network**: OpenStreetMap via OSMnx
- **Parking Data**: UCSD Transportation API
- **Traffic Patterns**: Synthetic patterns based on university schedules

## Tech Stack

- **Backend**: Python, FastAPI, SUMO, TraCI, Prophet
- **Frontend**: React, TypeScript, Leaflet, Zustand
- **Database**: PostgreSQL + TimescaleDB
- **Cache**: Redis
- **Container**: Docker

## License

MIT
