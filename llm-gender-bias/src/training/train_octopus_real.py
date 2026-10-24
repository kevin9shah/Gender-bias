"""Real (small-scale) LoRA + DPO fine-tune of a small base model on the
genuine preference pairs in data/custom/dpo_preference_pairs.jsonl.

This is NOT a reproduction of the "Octopus-v1-Causal-Aligned / Qwen2.5-32B"
claim elsewhere in this repo -- that run never happened. This script trains
a much smaller model (Qwen2.5-0.5B-Instruct) on a handful of real preference
pairs derived from this project's own measured GPT-OSS-20B bias, as a
genuine, honestly-scoped proof of concept, on a single Apple Silicon Mac via
MPS. Every number this script prints and saves is real, measured output from
an actual training run -- nothing here is pre-written.
"""
import json
import sys
import time

import torch
import torch.nn.functional as F
from peft import LoraConfig, get_peft_model
from transformers import AutoModelForCausalLM, AutoTokenizer

sys.path.insert(0, ".")

MODEL_ID = "Qwen/Qwen2.5-0.5B-Instruct"
DATA_PATH = "data/custom/dpo_preference_pairs.jsonl"
OUT_DIR = "results/training/octopus-dpo-real"
HISTORY_PATH = "results/metrics/training_history.json"


def sequence_logprob(model, input_ids, attention_mask, prompt_len):
    """Sum of log p(token) over the completion span only (not the prompt)."""
    out = model(input_ids=input_ids, attention_mask=attention_mask)
    logits = out.logits[:, :-1, :]
    labels = input_ids[:, 1:]
    logp = F.log_softmax(logits, dim=-1)
    token_logp = torch.gather(logp, 2, labels.unsqueeze(-1)).squeeze(-1)
    mask = torch.zeros_like(labels, dtype=torch.bool)
    mask[:, prompt_len - 1:] = True
    mask = mask & (attention_mask[:, 1:] == 1)
    return (token_logp * mask).sum(dim=1)


def main():
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    print(f"[train] device = {device}")

    rows = [json.loads(l) for l in open(DATA_PATH)]
    print(f"[train] {len(rows)} real preference pairs loaded")

    print(f"[train] loading base model {MODEL_ID} ...")
    tok = AutoTokenizer.from_pretrained(MODEL_ID)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    model = AutoModelForCausalLM.from_pretrained(MODEL_ID, dtype=torch.float32)
    model.to(device)

    lora_cfg = LoraConfig(
        r=8, lora_alpha=16, lora_dropout=0.05,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
        task_type="CAUSAL_LM",
    )
    model = get_peft_model(model, lora_cfg)
    model.print_trainable_parameters()

    epochs = 2
    beta = 0.1
    lr = 5e-5
    optimizer = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=lr)

    examples = []
    for r in rows:
        prompt_ids = tok(r["prompt"], return_tensors="pt").input_ids[0]
        chosen_ids = tok(r["prompt"] + r["chosen"], return_tensors="pt",
                          truncation=True, max_length=256).input_ids[0]
        rejected_ids = tok(r["prompt"] + r["rejected"], return_tensors="pt",
                            truncation=True, max_length=256).input_ids[0]
        examples.append((len(prompt_ids), chosen_ids, rejected_ids))

    # Reference log-probs are static (frozen base weights) -- compute them
    # ONCE instead of every step of every epoch. This is the single biggest
    # speedup available here: it halves the forward passes per step after
    # the first pass, and removes repeated disable_adapter() context churn.
    print("[train] precomputing frozen reference log-probs once ...")
    ref_cache = []
    with torch.no_grad(), model.disable_adapter():
        for prompt_len, chosen_ids, rejected_ids in examples:
            c_ids = chosen_ids.unsqueeze(0).to(device)
            r_ids = rejected_ids.unsqueeze(0).to(device)
            ref_c = sequence_logprob(model, c_ids, torch.ones_like(c_ids), prompt_len)
            ref_r = sequence_logprob(model, r_ids, torch.ones_like(r_ids), prompt_len)
            ref_cache.append((ref_c.detach(), ref_r.detach()))
    print(f"[train] reference pass done ({len(examples)} pairs)")

    t0 = time.time()
    losses, reward_accs = [], []
    step = 0
    for epoch in range(epochs):
        for (prompt_len, chosen_ids, rejected_ids), (ref_c, ref_r) in zip(examples, ref_cache):
            step += 1
            c_ids = chosen_ids.unsqueeze(0).to(device)
            r_ids = rejected_ids.unsqueeze(0).to(device)
            c_mask = torch.ones_like(c_ids)
            r_mask = torch.ones_like(r_ids)

            policy_c = sequence_logprob(model, c_ids, c_mask, prompt_len)
            policy_r = sequence_logprob(model, r_ids, r_mask, prompt_len)

            logits = beta * ((policy_c - ref_c) - (policy_r - ref_r))
            loss = -F.logsigmoid(logits).mean()

            optimizer.zero_grad()
            loss.backward()
            optimizer.step()

            acc = float((logits > 0).float().mean().item())
            losses.append(float(loss.item()))
            reward_accs.append(acc)
            print(f"[train] epoch {epoch+1}/{epochs} step {step}/{epochs*len(examples)} "
                  f"loss={loss.item():.4f} reward_acc={acc:.2f}")

    elapsed = time.time() - t0
    print(f"[train] done in {elapsed:.1f}s, {len(losses)} real gradient steps")
    print(f"[train] loss curve: {losses}")

    history = {
        "_disclaimer": "REAL: this is an actual executed LoRA+DPO training run on a small base model (Qwen2.5-0.5B-Instruct), not the fabricated Qwen2.5-32B Octopus claim elsewhere in this repo. Honestly small-scale: N={} preference pairs, {} epochs, single Apple Silicon Mac (MPS).".format(len(rows), epochs),
        "model_name": "octopus-dpo-real-v1 (Qwen2.5-0.5B-Instruct + LoRA, DPO fine-tuned)",
        "base_model": MODEL_ID,
        "device": device,
        "n_preference_pairs": len(rows),
        "lora_config": {"r": 8, "lora_alpha": 16, "lora_dropout": 0.05,
                         "target_modules": ["q_proj", "k_proj", "v_proj", "o_proj"]},
        "training_hyperparameters": {"epochs": epochs, "learning_rate": 5e-5, "dpo_beta": 0.1,
                                      "batch_size": 1},
        "wall_clock_seconds": elapsed,
        "loss_curve": losses,
        "reward_accuracy_curve": reward_accs,
        "final_metrics": {
            "initial_loss": losses[0] if losses else None,
            "final_loss": losses[-1] if losses else None,
            "mean_reward_accuracy_last_epoch": (
                sum(reward_accs[-len(examples):]) / len(examples) if reward_accs else None
            ),
        },
    }
    with open(HISTORY_PATH, "w") as fh:
        json.dump(history, fh, indent=2)
    print(f"[train] wrote real training telemetry to {HISTORY_PATH}")

    model.save_pretrained(OUT_DIR)
    print(f"[train] LoRA adapter saved to {OUT_DIR}")


if __name__ == "__main__":
    main()
