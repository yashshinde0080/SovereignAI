import type {SidebarsConfig} from '@docusaurus/plugin-content-docs';

const sidebars: SidebarsConfig = {
  docsSidebar: [
    {
      type: 'category',
      label: 'Get Started',
      collapsed: false,
      items: [
        'get-started/install',
        'get-started/quickstart',
        'get-started/requirements',
      ],
    },
    {
      type: 'category',
      label: 'Architecture',
      collapsed: false,
      items: [
        'architecture/overview',
        'architecture/data-flow',
        'architecture/tech-stack',
      ],
    },
    {
      type: 'category',
      label: 'Inference Engines',
      collapsed: false,
      items: [
        'engines/overview',
        'engines/fullram',
        'engines/layerstream',
        'engines/cloud-api',
        'engines/kv-cache-and-algorithms',
      ],
    },
    {
      type: 'category',
      label: 'Subsystems',
      collapsed: false,
      items: [
        'subsystems/hardware-profiler',
        'subsystems/rag-and-vectorstore',
        'subsystems/security-and-plugins',
        'subsystems/telemetry-and-storage',
      ],
    },
    {
      type: 'category',
      label: 'Reference & Deployment',
      collapsed: false,
      items: [
        'reference/api-and-cli',
        'deployment/portable-release',
        'reference/known-gaps',
      ],
    },
  ],
};

export default sidebars;
