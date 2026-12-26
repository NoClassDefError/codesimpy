// MyST plugin: links every page to the same page in the other language.
//
// The English site (docs/myst.yml) is served from <site>/ and the Chinese one
// (docs/zh/myst.yml) from <site>/zh/, each with its own table of contents. Both use the
// same file names, so page <name>.md is <site>/<name>/ and <site>/zh/<name>/.
const site = (process.env.SITE_URL || 'https://noclassdeferror.github.io/codesimpy').replace(/\/+$/, '');

const languageSwitch = {
  name: 'language-switch',
  doc: 'Link each page to its counterpart in the other language.',
  stage: 'document',
  plugin: (_, utils) => (tree, file) => {
    const path = String(file.path).replace(/\\/g, '/');
    const name = path.split('/').pop().replace(/\.md$/, '');
    if (name.startsWith('README')) {
      // The READMEs have their own switch, which links the files for GitHub.
      for (const link of utils.selectAll('link', tree)) {
        if (link.url === 'README.md') link.url = `${site}/`;
        if (link.url === 'README.zh-CN.md') link.url = `${site}/zh/`;
      }
      return;
    }
    const chinese = path.includes('/zh/');
    const text = (value) => ({ type: 'text', value });
    const link = (value, url) => ({ type: 'link', url, children: [text(value)] });
    tree.children.unshift({
      type: 'paragraph',
      children: chinese
        ? [link('English', `${site}/${name}/`), text(' | 简体中文')]
        : [text('English | '), link('简体中文', `${site}/zh/${name}/`)],
    });
  },
};

export default { name: 'Language switch', transforms: [languageSwitch] };
