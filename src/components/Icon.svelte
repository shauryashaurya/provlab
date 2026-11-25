<script>
  let { name, size = 16 } = $props();
  const PATHS = {
    plus: 'M12 5v14M5 12h14', minus: 'M5 12h14', fit: 'M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5',
    lr: 'M4 12h15M14 7l5 5-5 5', tb: 'M12 4v15M7 14l5 5 5-5', reset: 'M4 4v6h6M5 10a8 8 0 1 1-1 5',
    labels: 'M4 7V5h16v2M12 5v14M9 19h6', max: 'M14 4h6v6M10 20H4v-6M20 4l-7 7M4 20l7-7', min: 'M20 10h-6V4M4 14h6v6M14 10l7-7M10 14l-7 7',
    save: 'M12 4v11M7 11l5 5 5-5M4 20h16', search: 'M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM20 20l-4-4', close: 'M6 6l12 12M18 6L6 18',
    menu: 'M4 7h16M4 12h16M4 17h16', book: 'M4 5a2 2 0 0 1 2-2h14v16H6a2 2 0 0 0-2 2zM8 7h8', graph: 'M6 7a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM18 13a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM6 21a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM8 5.5l8 4.5M8 18.5l8-7',
    panel: 'M4 4h16v16H4zM9 4v16', panelr: 'M4 4h16v16H4zM15 4v16', map: 'M9 4 3 7v13l6-3 6 3 6-3V4l-6 3zM9 4v13M15 7v13',
  };
</script>
<svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d={PATHS[name]} /></svg>
