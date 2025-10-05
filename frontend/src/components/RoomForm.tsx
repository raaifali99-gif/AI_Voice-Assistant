import React, { useState } from "react";

interface Props {
  onStart: (roomName: string, displayName: string) => void;
  onStop: () => void;
}

const RoomForm: React.FC<Props> = ({ onStart, onStop }) => {
  const [roomName, setRoomName] = useState("");
  const [displayName, setDisplayName] = useState("");

  return (
    <div style={{ margin: "20px" }}>
      <input
        placeholder="Room Name"
        value={roomName}
        onChange={(e) => setRoomName(e.target.value)}
      />
      <input
        placeholder="Your Name"
        value={displayName}
        onChange={(e) => setDisplayName(e.target.value)}
      />
      <button onClick={() => onStart(roomName, displayName)}>Start</button>
      <button onClick={onStop}>Stop</button>
    </div>
  );
};

export default RoomForm;
