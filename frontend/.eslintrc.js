const { resolve } = require('path');

/** @type {import('eslint').Linter.Config} */
module.exports = {
  extends: ['next/core-web-vitals'],
  rules: {
    '@next/next/no-html-link-for-pages': ['error', resolve(__dirname, 'src/app')],
  },
};
