// MyST plugin: drops the "English | 简体中文" line of the READMEs, which links the files for
// GitHub. On the site the language link is in the top bar (navbar.md, language-switch.js).
const readmeSwitch = {
  name: 'readme-language-line',
  doc: 'Remove the language line of the READMEs.',
  stage: 'document',
  plugin: (_, utils) => (tree) => {
    for (const parent of [tree, ...utils.selectAll('block', tree)]) {
      parent.children = parent.children.filter((node) => node.type !== 'paragraph'
        || !node.children.some((link) => ['README.md', 'README.zh-CN.md'].includes(link.url)));
    }
  },
};

export default { name: 'README language line', transforms: [readmeSwitch] };
