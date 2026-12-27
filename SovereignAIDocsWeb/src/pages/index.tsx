import type {ReactNode} from 'react';
import Link from '@docusaurus/Link';
import useBaseUrl from '@docusaurus/useBaseUrl';
import Layout from '@theme/Layout';
import styles from './index.module.css';

const SECTIONS = [
  {
    title: '01 / Get Started & Install',
    description:
      'Run SovereignAI Edge via one-click launchers, uv/pip backend, Next.js + Electron desktop, or USB portable ZIP.',
    to: '/docs/get-started/install',
  },
  {
    title: '02 / System Architecture',
    description:
      'FastAPI /v1/* gateway, ModelManager locking, TaskResolver introspection, and relative USB-safe workspace layout.',
    to: '/docs/architecture/overview',
  },
  {
    title: '03 / Dual Local + Cloud Engines',
    description:
      'FullRAM for maximum speed, LayerStream for low-RAM disk-streamed inference, and CloudAPI for encrypted external providers.',
    to: '/docs/engines/overview',
  },
  {
    title: '04 / Hardware Profiler & KV Cache',
    description:
      'llmfit scoring, threshold fallback, StatefulCache (transformers 5.x hybrid), and device-cache memory budgets.',
    to: '/docs/subsystems/hardware-profiler',
  },
  {
    title: '05 / API & Typer CLI Reference',
    description:
      'OpenAI-compatible /v1/chat/completions SSE streaming, /v1/cloud/* endpoints, WebSocket /ws/metrics, and sovereign CLI.',
    to: '/docs/reference/api-and-cli',
  },
  {
    title: '06 / Portable Windows Release',
    description:
      'Build self-contained relocatable Windows x64 bundles with Script_portable.ps1 and Script_zip.ps1.',
    to: '/docs/deployment/portable-release',
  },
];

export default function Home(): ReactNode {
  const logoUrl = useBaseUrl('/img/sovereign.png');

  return (
    <Layout
      title="Documentation"
      description="Portable local-first LLM runtime with FullRAM, LayerStream, and optional CloudAPI.">
      <main className={styles.main}>
        <section className={styles.hero}>
          <div className={styles.heroHeader}>
            <img
              src={logoUrl}
              alt="SovereignAI Edge Logo"
              className={styles.heroLogo}
            />
            <div>
              <div className={styles.badge}>LOCAL-FIRST · PORTABLE · ZERO-TELEMETRY</div>
              <h1 className={styles.title}>SovereignAI Edge Docs</h1>
            </div>
          </div>
          <p className={styles.subtitle}>
            Run large language models on consumer hardware or directly from a USB drive.
            Backed by a unified FastAPI gateway, automatic hardware profiling, FullRAM &amp;
            LayerStream engines, local FAISS RAG, and optional Fernet-encrypted CloudAPI routing.
          </p>
          <div className={styles.actions}>
            <Link className="button button--primary" to="/docs/get-started/install">
              Install &amp; Quickstart
            </Link>
            <Link className="button button--secondary" to="/docs/architecture/overview">
              Architecture Overview
            </Link>
          </div>
        </section>

        <section className={styles.grid}>
          {SECTIONS.map((item) => (
            <Link key={item.to} to={item.to} className={styles.card}>
              <h2 className={styles.cardTitle}>{item.title}</h2>
              <p className={styles.cardDesc}>{item.description}</p>
            </Link>
          ))}
        </section>
      </main>
    </Layout>
  );
}
