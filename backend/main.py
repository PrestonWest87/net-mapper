import os
import json
import asyncio
import networkx as nx
import redis.asyncio as redis
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager

# --- Configuration & State ---
# Initialize the mathematical graph engine
# MultiDiGraph allows multiple types of links (CDP vs BGP) between same nodes
net_graph = nx.MultiDiGraph()
connected_clients = set()
redis_client = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Handles startup and shutdown events.
    Ensures Redis connection is established and closed cleanly.
    """
    global redis_client
    redis_host = os.getenv("REDIS_HOST", "localhost")
    try:
        redis_client = redis.Redis(host=redis_host, port=6379, decode_responses=True)
        print(f"Connected to Redis at {redis_host}")
    except Exception as e:
        print(f"Failed to connect to Redis: {e}")
    
    yield
    # Shutdown logic
    if redis_client:
        await redis_client.close()

# Initialize FastAPI with the lifespan manager
app = FastAPI(lifespan=lifespan)

# Setup Template engine
templates = Jinja2Templates(directory="templates")

# --- Helper Functions ---

async def broadcast_graph():
    """
    Converts the NetworkX graph to a JSON format D3.js understands 
    and blasts it out to all connected browser clients via WebSockets.
    """
    if not connected_clients:
        return
    
    # Convert graph to node-link format
    graph_data = nx.node_link_data(net_graph)
    message = json.dumps(graph_data)
    
    # Broadcast to all active WebSockets
    for client in list(connected_clients):
        try:
            await client.send_text(message)
        except Exception:
            connected_clients.remove(client)

# --- API Endpoints ---

@app.post("/api/l2")
async def receive_l2_telemetry(request: Request):
    """
    Receives Layer 2 / CDP telemetry from Telegraf (MDT).
    """
    try:
        data = await request.json()
        
        # Prototype logic: 
        # When Telegraf hits this, ensure we have a 'local' anchor node.
        # Future enhancement: Parse the specific CDP neighbor from the Cisco YANG payload
        if not net_graph.has_node("Core-Router"):
            net_graph.add_node("Core-Router", type="local_device", label="Core Router")
            
        await broadcast_graph()
        return {"status": "success", "message": "L2 telemetry received"}
    except Exception as e:
        print(f"Error processing L2 telemetry: {e}")
        return {"status": "error", "message": str(e)}

@app.post("/api/bgp")
async def receive_bgp_update(request: Request):
    """
    Receives BGP updates from the ExaBGP webhook.
    """
    try:
        data = await request.json()
        
        # We only care about BGP update/announce messages
        if data.get("type") == "update":
            neighbor_ip = data["neighbor"]["ip"]
            remote_asn = data["neighbor"]["asn"]["peer"]
            
            # Ensure the Core exists
            if not net_graph.has_node("Core-Router"):
                net_graph.add_node("Core-Router", type="local_device", label="Core Router")

            # Add/Update the neighbor node
            net_graph.add_node(neighbor_ip, type="bgp_peer", asn=remote_asn)
            
            # Draw the logical BGP edge
            net_graph.add_edge("Core-Router", neighbor_ip, type="BGP", protocol="ebgp")
            
            print(f"BGP Update: Neighbor {neighbor_ip} (AS{remote_asn})")
            await broadcast_graph()
            
        return {"status": "success"}
    except Exception as e:
        print(f"Error processing BGP update: {e}")
        return {"status": "error", "message": str(e)}

# --- Web & WebSocket Routes ---

@app.get("/")
async def get_dashboard(request: Request):
    """
    Serves the main D3.js visualization page.
    """
    # Fixed for modern FastAPI/Starlette signature
    return templates.TemplateResponse(request=request, name="index.html")

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """
    Handles live WebSocket connections from the browser.
    """
    await websocket.accept()
    connected_clients.add(websocket)
    
    # Send the current state of the graph immediately upon connection
    await broadcast_graph()
    
    try:
        while True:
            # Keep the connection alive
            await websocket.receive_text()
    except WebSocketDisconnect:
        connected_clients.remove(websocket)