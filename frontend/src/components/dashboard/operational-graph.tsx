"use client";

import {
  Background,
  Controls,
  MiniMap,
  ReactFlow,
  type Edge,
  type Node,
  type NodeMouseHandler,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useMemo, useState } from "react";
import type { CanonicalState, GraphNode } from "@/lib/types";
import { SectionKicker } from "./health-cards";

const ZONE_X: Record<string, number> = {
  "zone-a": 80,
  "zone-b": 380,
  "zone-c": 680,
  "zone-d": 980,
};

export function OperationalGraph({ state }: { state: CanonicalState }) {
  const [selected, setSelected] = useState<GraphNode | null>(null);
  const { nodes, edges } = useMemo(() => layout(state), [state]);

  const onNodeClick: NodeMouseHandler = (_event, node) => {
    const match = state.graph.nodes.find((item) => item.id === node.id) ?? null;
    setSelected(match);
  };

  const related = selected
    ? state.graph.edges.filter((edge) => edge.source === selected.id || edge.target === selected.id)
    : [];

  return (
    <section id="operational-graph" className="rounded-lg border border-line bg-ink-900/80 shadow-panel">
      <div className="flex items-center justify-between border-b border-line px-4 py-3">
        <div>
          <SectionKicker>Live operational graph</SectionKicker>
          <div className="mt-1 text-sm text-zinc-200">Same domain model the optimizer solves against</div>
        </div>
        <div className="text-[11px] text-mist">{state.graph.nodes.length} nodes · {state.graph.edges.length} edges</div>
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-[1fr_280px]">
        <div className="h-[520px]">
          <ReactFlow
            nodes={nodes}
            edges={highlight(edges, selected?.id)}
            onNodeClick={onNodeClick}
            fitView
            minZoom={0.25}
            maxZoom={1.6}
            proOptions={{ hideAttribution: true }}
            colorMode="dark"
          >
            <Background color="#232a36" gap={18} />
            <Controls />
            <MiniMap
              pannable
              zoomable
              maskColor="rgba(7,8,10,0.7)"
              nodeColor={(node) => (node.type === "zone" ? "#d7a13b" : "#3d4a5c")}
            />
          </ReactFlow>
        </div>
        <aside className="border-l border-line p-4 text-sm">
          <div className="text-[11px] uppercase tracking-[0.16em] text-mist">Selection</div>
          {selected ? (
            <div className="mt-3 space-y-3">
              <div className="text-zinc-100">{selected.label}</div>
              <div className="font-mono text-[11px] text-sand">{selected.type}</div>
              <dl className="space-y-1 text-[12px] text-mist">
                {Object.entries(selected.data).map(([key, value]) => (
                  <div key={key} className="flex justify-between gap-3">
                    <dt className="capitalize">{key.replaceAll("_", " ")}</dt>
                    <dd className="text-zinc-300">{String(value)}</dd>
                  </div>
                ))}
              </dl>
              <div className="text-[11px] uppercase tracking-[0.16em] text-mist">Relationships</div>
              <ul className="space-y-1 text-[12px] text-zinc-300">
                {related.map((edge) => (
                  <li key={edge.id}>
                    {edge.source} — {edge.label} → {edge.target}
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            <p className="mt-3 text-mist">Click a node to inspect workers, waves, orders, and constraints.</p>
          )}
        </aside>
      </div>
    </section>
  );
}

function layout(state: CanonicalState): { nodes: Node[]; edges: Edge[] } {
  const workerIndex: Record<string, number> = {};
  const nodes: Node[] = state.graph.nodes.map((node) => {
    if (node.type === "warehouse") {
      return base(node, { x: 520, y: 20 }, "#d7a13b");
    }
    if (node.type === "zone") {
      return base(node, { x: ZONE_X[node.id] ?? 100, y: 140 }, "#d7a13b", true);
    }
    if (node.type === "orders") {
      const zone = String(node.data.zone_id ?? "");
      return base(node, { x: (ZONE_X[zone] ?? 100) + 20, y: 250 }, "#5b8def");
    }
    if (node.type === "wave") {
      const zone = String(node.data.zone_id ?? "");
      const idx = Number(node.id.replace(/\D/g, "")) || 0;
      return base(node, { x: (ZONE_X[zone] ?? 100) + (idx % 3) * 28, y: 40 + (idx % 2) * 18 }, "#9aa3b2");
    }
    if (node.type === "worker") {
      const zone = String(node.data.zone_id ?? "zone-a");
      workerIndex[zone] = (workerIndex[zone] ?? 0) + 1;
      const col = (workerIndex[zone] - 1) % 6;
      const row = Math.floor((workerIndex[zone] - 1) / 6);
      return base(
        node,
        { x: (ZONE_X[zone] ?? 100) + col * 36, y: 340 + row * 36 },
        node.data.callout ? "#e85d4c" : "#3dba8b",
      );
    }
    if (node.id.startsWith("cap-")) {
      const zone = String(node.data.zone_id ?? "zone-a");
      return base(node, { x: (ZONE_X[zone] ?? 100) + 80, y: 210 }, "#8b93a1");
    }
    return base(node, { x: 20, y: 80 }, "#e85d4c");
  });

  const edges: Edge[] = state.graph.edges
    .filter((edge) => edge.kind !== "capable_of")
    .map((edge) => ({
      id: edge.id,
      source: edge.source,
      target: edge.target,
      label: edge.kind === "assigned_to" ? "" : edge.label,
      style: { stroke: "#2c3444", strokeWidth: 1 },
      labelStyle: { fill: "#8b93a1", fontSize: 9 },
    }));

  return { nodes, edges };
}

function base(node: GraphNode, position: { x: number; y: number }, color: string, large = false): Node {
  return {
    id: node.id,
    position,
    data: { label: node.label },
    style: {
      background: "#12151c",
      color: "#e7ebf2",
      border: `1px solid ${color}`,
      borderRadius: 6,
      fontSize: 11,
      padding: large ? 10 : 6,
      width: large ? 140 : undefined,
    },
  };
}

function highlight(edges: Edge[], selectedId?: string): Edge[] {
  if (!selectedId) return edges;
  return edges.map((edge) => {
    const active = edge.source === selectedId || edge.target === selectedId;
    return {
      ...edge,
      style: { stroke: active ? "#d7a13b" : "#2c3444", strokeWidth: active ? 2 : 1 },
    };
  });
}
