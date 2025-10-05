import React from "react";

interface Message {
  speaker: "user" | "assistant";
  text: string;
}

interface Props {
  messages: Message[];
}

const Transcript: React.FC<Props> = ({ messages }) => {
  return (
    <div style={{ margin: "20px", maxHeight: "300px", overflowY: "auto" }}>
      {messages.map((msg, idx) => (
        <div key={idx} style={{ margin: "5px 0" }}>
          <strong>{msg.speaker}:</strong> {msg.text}
        </div>
      ))}
    </div>
  );
};

export default Transcript;
