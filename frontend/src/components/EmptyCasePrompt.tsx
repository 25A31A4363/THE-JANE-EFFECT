import React from "react";
import { Link } from "react-router-dom";
import { FolderPlus } from "lucide-react";

interface EmptyCasePromptProps {
  title?: string;
  description?: string;
}

export const EmptyCasePrompt: React.FC<EmptyCasePromptProps> = ({
  title = "No Active Investigation Selected",
  description = "Create a case or select an existing case from the workspace header to inspect documents, evidence, and analysis.",
}) => {
  return (
    <div
      className="surface-panel"
      style={{
        padding: "2.5rem",
        textAlign: "center",
        maxWidth: "560px",
        margin: "2.5rem auto",
      }}
    >
      <div
        style={{
          width: "44px",
          height: "44px",
          borderRadius: "4px",
          border: "1px solid #333333",
          backgroundColor: "#171717",
          display: "grid",
          placeItems: "center",
          margin: "0 auto 1rem",
        }}
      >
        <FolderPlus size={20} color="#D90416" />
      </div>
      <h2 className="font-serif" style={{ fontSize: "1.25rem", marginBottom: "0.5rem" }}>
        {title}
      </h2>
      <p style={{ fontSize: "0.86rem", color: "#A0A0A0", lineHeight: 1.55, marginBottom: "1.25rem" }}>
        {description}
      </p>
      <Link to="/workspace/cases" className="btn btn-primary">
        Open Case Management
      </Link>
    </div>
  );
};
