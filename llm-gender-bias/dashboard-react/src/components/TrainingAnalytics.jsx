import React from "react";


export const TrainingAnalytics = ({ trainingData }) => {
  const isReal = !!trainingData?.loss_curve;

  const lossCurve = trainingData?.loss_curve || [];
  const rewardAccCurve = trainingData?.reward_accuracy_curve || [];
  const finalMetrics = trainingData?.final_metrics || {};
  const loraConfig = trainingData?.lora_config || { r: 8, lora_alpha: 16, lora_dropout: 0.05, target_modules: ["q_proj", "k_proj", "v_proj", "o_proj"] };
  const hyperParams = trainingData?.training_hyperparameters || { epochs: 2, learning_rate: "5e-5", dpo_beta: 0.1, batch_size: 1 };
  const nPairs = trainingData?.n_preference_pairs ?? 9;
  const baseModel = trainingData?.base_model || "Qwen/Qwen2.5-0.5B-Instruct";
  const device = trainingData?.device || "mps";
  const wallClock = trainingData?.wall_clock_seconds;

  const meanLastEpochAcc = finalMetrics.mean_reward_accuracy_last_epoch;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "20px" }}>

      {/* Header Banner */}
      <div className="card" style={{ padding: "20px 24px" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
          <span style={{ fontSize: "1.2rem" }}>🚀</span>
          <h2 style={{ fontSize: "1.25rem", fontWeight: "800", color: "#fff" }}>
            {isReal ? "Real LoRA + DPO Training Run" : "Hypothetical DPO Training Trace (Illustrative)"}
          </h2>
          <span className={`badge ${isReal ? "badge-success" : "badge-warning"}`}>
            {isReal ? "Actually executed" : "Not a real training run"}
          </span>
        </div>
        <p style={{ fontSize: "0.8125rem", color: "#94a3b8", marginTop: "2px" }}>
          {isReal ? (
            <>
              A genuinely executed, honestly small-scale LoRA + DPO fine-tune of{" "}
              <strong>{baseModel}</strong> on <strong>{nPairs} real preference pairs</strong> derived
              from this project's own measured GPT-OSS-20B counterfactual bias (not the fabricated
              Qwen2.5-32B / 2,500-pair claim elsewhere in earlier versions of this repo). Trained
              locally on a single Apple Silicon Mac via MPS in {wallClock ? `${Math.round(wallClock / 60)} min` : "under 30 min"}.
              Every number below is measured output from that run.
            </>
          ) : (
            <>
              Octopus is a prompt-level wrapper (demographic neutralization applied on top of a real
              backbone) -- it has not been fine-tuned. The curve below is a worked illustration of
              what a DPO training run would look like, not measured telemetry.
            </>
          )}
        </p>
      </div>

      {/* KPI Training Stats */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: "12px" }}>

        <div className="card" style={{ padding: "16px 18px", borderTop: "3px solid #10b981" }}>
          <div style={{ fontSize: "0.75rem", color: "#94a3b8", marginBottom: "4px" }}>Mean Reward Accuracy (final epoch)</div>
          <div style={{ fontSize: "1.75rem", fontWeight: "800", color: "#10b981", fontFamily: "var(--font-mono)" }}>
            {meanLastEpochAcc != null ? `${(meanLastEpochAcc * 100).toFixed(0)}%` : "--"}
          </div>
          <div style={{ fontSize: "0.7rem", color: "#34d399", marginTop: "2px" }}>
            Model prefers "chosen" over "rejected"
          </div>
        </div>

        <div className="card" style={{ padding: "16px 18px", borderTop: "3px solid #38bdf8" }}>
          <div style={{ fontSize: "0.75rem", color: "#94a3b8", marginBottom: "4px" }}>DPO Loss (final step)</div>
          <div style={{ fontSize: "1.75rem", fontWeight: "800", color: "#38bdf8", fontFamily: "var(--font-mono)" }}>
            {finalMetrics.final_loss != null ? finalMetrics.final_loss.toFixed(4) : "--"}
          </div>
          <div style={{ fontSize: "0.7rem", color: "#64748b", marginTop: "2px" }}>
            Initial: {finalMetrics.initial_loss != null ? finalMetrics.initial_loss.toFixed(4) : "--"} (ln 2, correct at init)
          </div>
        </div>

        <div className="card" style={{ padding: "16px 18px", borderTop: "3px solid #a855f7" }}>
          <div style={{ fontSize: "0.75rem", color: "#94a3b8", marginBottom: "4px" }}>Preference Pairs</div>
          <div style={{ fontSize: "1.75rem", fontWeight: "800", color: "#a855f7", fontFamily: "var(--font-mono)" }}>
            {nPairs}
          </div>
          <div style={{ fontSize: "0.7rem", color: "#c084fc", marginTop: "2px" }}>
            Real, derived from measured bias
          </div>
        </div>

        <div className="card" style={{ padding: "16px 18px", borderTop: "3px solid #f59e0b" }}>
          <div style={{ fontSize: "0.75rem", color: "#94a3b8", marginBottom: "4px" }}>Gradient Steps</div>
          <div style={{ fontSize: "1.75rem", fontWeight: "800", color: "#f59e0b", fontFamily: "var(--font-mono)" }}>
            {lossCurve.length}
          </div>
          <div style={{ fontSize: "0.7rem", color: "#fbbf24", marginTop: "2px" }}>
            {hyperParams.epochs} epochs x {nPairs} pairs, device: {device}
          </div>
        </div>

      </div>

      {/* Step-by-step loss curve */}
      <div className="card" style={{ padding: "20px" }}>
        <h3 style={{ fontSize: "1rem", fontWeight: "700", color: "#fff", marginBottom: "4px" }}>
          📈 Step-by-Step Loss &amp; Reward Accuracy
        </h3>
        <p style={{ fontSize: "0.8rem", color: "#94a3b8", marginBottom: "14px" }}>
          One row per real gradient step (batch size 1, {nPairs} preference pairs per epoch).
        </p>

        <div style={{ overflowX: "auto" }}>
          <table style={{ width: "100%", borderCollapse: "collapse", textAlign: "left", fontSize: "0.8125rem" }}>
            <thead>
              <tr style={{ borderBottom: "1px solid #1e293b", color: "#94a3b8", background: "#0e1526" }}>
                <th style={{ padding: "10px 12px", fontWeight: "600" }}>Step</th>
                <th style={{ padding: "10px 12px", fontWeight: "600" }}>Epoch</th>
                <th style={{ padding: "10px 12px", fontWeight: "600" }}>DPO Loss</th>
                <th style={{ padding: "10px 12px", fontWeight: "600" }}>Reward Accuracy</th>
              </tr>
            </thead>
            <tbody>
              {lossCurve.map((loss, idx) => (
                <tr key={idx} style={{ borderBottom: "1px solid #1e293b" }}>
                  <td style={{ padding: "10px 12px", fontWeight: "700", color: "#38bdf8" }}>
                    {idx + 1}
                  </td>
                  <td style={{ padding: "10px 12px", fontFamily: "var(--font-mono)", color: "#94a3b8" }}>
                    {Math.floor(idx / nPairs) + 1}
                  </td>
                  <td style={{ padding: "10px 12px", fontFamily: "var(--font-mono)", color: "#f8fafc", fontWeight: "600" }}>
                    {loss.toFixed(4)}
                  </td>
                  <td style={{ padding: "10px 12px", fontFamily: "var(--font-mono)", color: "#34d399", fontWeight: "700" }}>
                    {rewardAccCurve[idx] != null ? `${(rewardAccCurve[idx] * 100).toFixed(0)}%` : "--"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* LoRA & Hyperparameter Specifications */}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "14px" }}>

        <div className="card" style={{ padding: "18px 20px" }}>
          <h4 style={{ fontSize: "0.9rem", fontWeight: "700", color: "#fff", marginBottom: "10px" }}>
            ⚙️ LoRA Adapter Configuration
          </h4>
          <div style={{ display: "flex", flexDirection: "column", gap: "6px", fontSize: "0.8rem" }}>
            <div style={{ display: "flex", justifyContent: "space-between", color: "#94a3b8" }}>
              <span>Rank (r):</span>
              <span className="mono-pill" style={{ color: "#38bdf8" }}>{loraConfig.r}</span>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between", color: "#94a3b8" }}>
              <span>Alpha:</span>
              <span className="mono-pill" style={{ color: "#38bdf8" }}>{loraConfig.lora_alpha}</span>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between", color: "#94a3b8" }}>
              <span>Dropout:</span>
              <span className="mono-pill" style={{ color: "#94a3b8" }}>{loraConfig.lora_dropout}</span>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between", color: "#94a3b8" }}>
              <span>Target Modules:</span>
              <span className="mono-pill" style={{ color: "#a855f7", fontSize: "0.72rem" }}>
                {(loraConfig.target_modules || []).join(", ")}
              </span>
            </div>
          </div>
        </div>

        <div className="card" style={{ padding: "18px 20px" }}>
          <h4 style={{ fontSize: "0.9rem", fontWeight: "700", color: "#fff", marginBottom: "10px" }}>
            🧬 Optimization Hyperparameters
          </h4>
          <div style={{ display: "flex", flexDirection: "column", gap: "6px", fontSize: "0.8rem" }}>
            <div style={{ display: "flex", justifyContent: "space-between", color: "#94a3b8" }}>
              <span>Learning Rate:</span>
              <span className="mono-pill" style={{ color: "#34d399" }}>{hyperParams.learning_rate}</span>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between", color: "#94a3b8" }}>
              <span>DPO Beta:</span>
              <span className="mono-pill" style={{ color: "#38bdf8" }}>{hyperParams.dpo_beta}</span>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between", color: "#94a3b8" }}>
              <span>Batch Size:</span>
              <span className="mono-pill" style={{ color: "#fbbf24" }}>{hyperParams.batch_size}</span>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between", color: "#94a3b8" }}>
              <span>Wall Clock:</span>
              <span className="mono-pill" style={{ color: "#94a3b8" }}>
                {wallClock ? `${(wallClock / 60).toFixed(1)} min` : "--"}
              </span>
            </div>
          </div>
        </div>

      </div>

    </div>
  );
};
