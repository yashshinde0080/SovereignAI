import {themes as prismThemes} from 'prism-react-renderer';
import type {Config} from '@docusaurus/types';
import type * as Preset from '@docusaurus/preset-classic';

const config: Config = {
  title: 'SovereignAI Edge',
  tagline: 'Portable local-first LLM runtime with FullRAM, LayerStream, and optional CloudAPI.',
  favicon: 'img/sovereign.png',

  future: {
    v4: true,
  },

  url: 'https://sovereignai.local',
  baseUrl: '/',

  organizationName: 'SovereignAI',
  projectName: 'SovereignAI',

  onBrokenLinks: 'throw',

  i18n: {
    defaultLocale: 'en',
    locales: ['en'],
  },

  presets: [
    [
      'classic',
      {
        docs: {
          sidebarPath: './sidebars.ts',
        },
        blog: false,
        theme: {
          customCss: './src/css/custom.css',
        },
      } satisfies Preset.Options,
    ],
  ],

  themeConfig: {
    colorMode: {
      defaultMode: 'dark',
      disableSwitch: false,
      respectPrefersColorScheme: true,
    },
    docs: {
      sidebar: {
        hideable: true,
        autoCollapseCategories: false,
      },
    },
    navbar: {
      title: 'SovereignAI Edge',
      logo: {
        alt: 'SovereignAI Edge',
        src: 'img/sovereign.png',
      },
      items: [
        {
          type: 'docSidebar',
          sidebarId: 'docsSidebar',
          position: 'left',
          label: 'Documentation',
        },
        {
          to: '/docs/get-started/install',
          label: 'Install',
          position: 'left',
        },
        {
          to: '/docs/engines/overview',
          label: 'Engines',
          position: 'left',
        },
        {
          to: '/docs/reference/api-and-cli',
          label: 'API & CLI',
          position: 'left',
        },
        {
          to: '/docs/deployment/portable-release',
          label: 'Portable Release',
          position: 'left',
        },
      ],
    },
    footer: {
      style: 'light',
      logo: {
        alt: 'SovereignAI Edge',
        src: 'img/sovereign.png',
        href: '/',
        width: 48,
        height: 48,
      },
      links: [
        {
          title: 'Get Started',
          items: [
            {label: 'Installation', to: '/docs/get-started/install'},
            {label: 'Quickstart & Working Flow', to: '/docs/get-started/quickstart'},
            {label: 'Portable Windows Release', to: '/docs/deployment/portable-release'},
          ],
        },
        {
          title: 'Core Architecture',
          items: [
            {label: 'System Architecture', to: '/docs/architecture/overview'},
            {label: 'FullRAM Engine', to: '/docs/engines/fullram'},
            {label: 'LayerStream Engine', to: '/docs/engines/layerstream'},
            {label: 'CloudAPI Engine', to: '/docs/engines/cloud-api'},
          ],
        },
        {
          title: 'Reference',
          items: [
            {label: 'API & CLI Reference', to: '/docs/reference/api-and-cli'},
            {label: 'Hardware Profiler & Memory', to: '/docs/subsystems/hardware-profiler'},
            {label: 'Security, Storage & Plugins', to: '/docs/subsystems/security-and-plugins'},
          ],
        },
      ],
      copyright: `SovereignAI Edge Documentation`,
    },
    prism: {
      theme: prismThemes.github,
      darkTheme: prismThemes.vsDark,
      additionalLanguages: ['bash', 'powershell', 'python', 'json', 'toml'],
    },
  } satisfies Preset.ThemeConfig,
};

export default config;
