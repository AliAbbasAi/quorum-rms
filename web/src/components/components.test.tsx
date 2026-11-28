import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { SAMPLES } from "../screens/DevComponents";
import { Button } from "./Button";
import { Measured } from "./Measured";
import { ProvenanceBadge } from "./ProvenanceBadge";
import { RevealSequence } from "./RevealSequence";
import { StrengthDots } from "./StrengthDots";

describe("Measured", () => {
  it("shows a computed value with its CI, strength and synthetic flag", () => {
    render(<Measured label="Post-loss re-entry" m={SAMPLES.computedStrong!} />);
    expect(screen.getByLabelText("Post-loss re-entry: 55.0%")).toHaveTextContent("55.0%");
    expect(screen.getByText(/95% range 41.0% to 68.0%/)).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Evidence: strong" })).toBeInTheDocument();
    expect(screen.getByText(/Synthetic data/)).toBeInTheDocument();
  });

  it("makes insufficient data look intentional, with the reason", () => {
    render(<Measured label="F01" m={SAMPLES.insufficient!} />);
    expect(screen.getByText("Not enough data yet")).toBeInTheDocument();
    expect(screen.getByText("needs 3 more losses (have 5, need 8)")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Evidence: insufficient" })).toBeInTheDocument();
  });

  it("explains values that cannot be measured from this data", () => {
    render(<Measured label="F08" m={SAMPLES.notComputable!} />);
    expect(screen.getByText("Not measurable from this data")).toBeInTheDocument();
    expect(screen.getByText(/no opening times/)).toBeInTheDocument();
  });

  it("opens evidence when clicked", async () => {
    const onEvidence = vi.fn();
    render(<Measured label="F01" m={SAMPLES.computedStrong!} onEvidence={onEvidence} />);
    await userEvent.click(screen.getByRole("button", { name: /F01/ }));
    expect(onEvidence).toHaveBeenCalledOnce();
    expect(screen.getByText("2 trades behind this →")).toBeInTheDocument();
  });

  it("labels model estimates", () => {
    render(<Measured label="Risk of ruin" m={SAMPLES.model!} />);
    expect(screen.getByText(/Model estimate/)).toBeInTheDocument();
    expect(screen.getByLabelText("Risk of ruin: 22.9%")).toBeInTheDocument();
  });
});

describe("StrengthDots and ProvenanceBadge", () => {
  it("fills one dot per tier", () => {
    const { container } = render(<StrengthDots strength="moderate" />);
    expect(container.querySelectorAll(".bg-cyan")).toHaveLength(2);
  });

  it("does not flag real data as synthetic", () => {
    render(<ProvenanceBadge m={{ provenance: "observed_finding", kind: "metric", data_origin: "real" }} />);
    expect(screen.getByText(/Observed/)).toBeInTheDocument();
    expect(screen.queryByText(/Synthetic data/)).not.toBeInTheDocument();
  });
});

describe("Button", () => {
  it("calls onClick and respects disabled", async () => {
    const onClick = vi.fn();
    const { rerender } = render(<Button onClick={onClick}>Go</Button>);
    await userEvent.click(screen.getByRole("button", { name: "Go" }));
    expect(onClick).toHaveBeenCalledOnce();
    rerender(<Button onClick={onClick} disabled>Go</Button>);
    await userEvent.click(screen.getByRole("button", { name: "Go" }));
    expect(onClick).toHaveBeenCalledOnce();
  });
});

describe("RevealSequence", () => {
  const steps = [
    { key: "a", title: "First", content: <p>one</p> },
    { key: "b", title: "Second", content: <p>two</p> },
  ];

  it("advances with the keyboard and finishes", async () => {
    const onFinish = vi.fn();
    render(<RevealSequence steps={steps} onFinish={onFinish} finishLabel="Done" />);
    expect(screen.getByRole("heading", { name: "First" })).toHaveFocus();
    await userEvent.keyboard("{ArrowRight}");
    expect(await screen.findByRole("heading", { name: "Second" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Done" }));
    expect(onFinish).toHaveBeenCalledOnce();
  });

  it("marks the current step for assistive tech", () => {
    render(<RevealSequence steps={steps} onFinish={() => {}} />);
    expect(screen.getByText("Level 1 of 2: First").closest("li")).toHaveAttribute("aria-current", "step");
  });
});
