;
// Appended to the site's entry script after the build (.github/workflows/docs.yml): the theme renders
// every video as a muted, looping autoplay clip without controls. This makes it a normal player:
// controls (sound, full screen, seeking), poster, no autoplay.
const site = new URL(import.meta.url).pathname.replace(/[^/]+\/[^/]+$/, ''); // this site's root
const setUpVideos = () => {
  for (const video of document.querySelectorAll('video[autoplay]')) {
    video.removeAttribute('autoplay');
    video.removeAttribute('loop');
    video.removeAttribute('muted');
    video.pause();
    video.muted = false;
    video.controls = true;
    video.preload = 'metadata';
    // figures/<name>.mp4 is served as <name>-<hash>.mp4 (<name> cut to 20 characters: keep it shorter); its poster is figures/<name>-poster.png, copied to the site root
    video.poster = `${site}${video.src.split('/').pop().replace(/(-[0-9a-f]{32})?\.mp4.*$/, '')}-poster.png`;
    video.style.width = '100%';
    video.load(); // back to the start, showing the poster
  }
};
new MutationObserver(setUpVideos).observe(document, { childList: true, subtree: true });
setUpVideos();
