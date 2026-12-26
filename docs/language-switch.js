;
// Appended to the site's entry script after the build (.github/workflows/docs.yml): the language
// link of the top bar opens the same page in the other language. Both sites use the same file
// names: <base>/<page>/ and <base>/zh/<page>/. Without this script the link opens the home page.
document.addEventListener('click', (event) => {
  const link = event.target.closest?.('a');
  if (!link || !['English', '简体中文'].includes(link.textContent.trim())) return;
  const root = new URL(import.meta.url).pathname.replace(/[^/]+\/[^/]+$/, ''); // this site's root
  const page = location.pathname.startsWith(root) ? location.pathname.slice(root.length) : '';
  link.href = (root.endsWith('/zh/') ? root.slice(0, -3) : `${root}zh/`) + page;
  if (event.button === 0 && !event.ctrlKey && !event.metaKey && !event.shiftKey) {
    event.preventDefault();
    event.stopPropagation();
    location.assign(link.href);
  }
}, true);
