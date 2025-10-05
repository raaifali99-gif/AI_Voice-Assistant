import axios from "axios";

const API_BASE = "http://127.0.0.1:8000"; // your FastAPI

export const fetchToken = async (roomName: string, identity: string) => {
  const res = await axios.post(`${API_BASE}/token`, { room_name: roomName, identity });
  return res.data;
};

export const startSession = async (roomName: string) => {
  const res = await axios.post(`${API_BASE}/session`, { room_name: roomName });
  return res.data;
};
