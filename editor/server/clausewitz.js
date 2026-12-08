/**
 * Clausewitz (Paradox Script) AST Parser & Serializer
 * Supports HOI4 1.20 syntax: comments, operators (=, <, >, <=, >=),
 * quoted strings, nested blocks, bare lists, and duplicate keys.
 */

export function stripBom(text) {
  return text.charCodeAt(0) === 0xfeff ? text.slice(1) : text;
}

export function tokenize(input) {
  const text = stripBom(input);
  const tokens = [];
  let i = 0;
  const len = text.length;

  while (i < len) {
    const ch = text[i];

    // Whitespace
    if (ch === ' ' || ch === '\t' || ch === '\r' || ch === '\n') {
      i++;
      continue;
    }

    // Comment
    if (ch === '#') {
      let end = i + 1;
      while (end < len && text[end] !== '\n') end++;
      tokens.push({ type: 'comment', value: text.slice(i + 1, end).trim() });
      i = end;
      continue;
    }

    // Braces
    if (ch === '{') {
      tokens.push({ type: 'lbrace', value: '{' });
      i++;
      continue;
    }
    if (ch === '}') {
      tokens.push({ type: 'rbrace', value: '}' });
      i++;
      continue;
    }

    // Operators
    if (ch === '=' || ch === '<' || ch === '>') {
      if ((ch === '<' || ch === '>') && text[i + 1] === '=') {
        tokens.push({ type: 'op', value: ch + '=' });
        i += 2;
      } else {
        tokens.push({ type: 'op', value: ch });
        i++;
      }
      continue;
    }

    // Quoted string
    if (ch === '"') {
      let end = i + 1;
      let str = '';
      while (end < len) {
        if (text[end] === '\\' && end + 1 < len) {
          str += text[end + 1];
          end += 2;
        } else if (text[end] === '"') {
          end++;
          break;
        } else {
          str += text[end];
          end++;
        }
      }
      tokens.push({ type: 'string', value: str, quoted: true });
      i = end;
      continue;
    }

    // Bare word / number / identifier
    let end = i;
    while (
      end < len &&
      !' \t\r\n{}#="<>'.includes(text[end])
    ) {
      end++;
    }
    const word = text.slice(i, end);
    tokens.push({ type: 'word', value: word, quoted: false });
    i = end;
  }

  return tokens;
}

/**
 * AST Node representation:
 * {
 *   type: 'root' | 'block' | 'prop' | 'value' | 'comment',
 *   key?: string,
 *   op?: '=' | '<' | '>' | '<=' | '>=',
 *   value?: string | number | boolean,
 *   quoted?: boolean,
 *   children?: Node[]
 * }
 */
export function parseClausewitz(input) {
  const tokens = tokenize(input);
  let pos = 0;

  function parseBlock(isRoot = false) {
    const children = [];
    while (pos < tokens.length) {
      const tok = tokens[pos];

      if (!isRoot && tok.type === 'rbrace') {
        pos++;
        break;
      }

      if (tok.type === 'comment') {
        children.push({ type: 'comment', value: tok.value });
        pos++;
        continue;
      }

      if (tok.type === 'lbrace') {
        // Anonymous block
        pos++;
        children.push({ type: 'block', key: null, op: null, children: parseBlock(false) });
        continue;
      }

      if (tok.type === 'word' || tok.type === 'string') {
        const next = tokens[pos + 1];
        if (next && next.type === 'op') {
          const key = tok.value;
          const op = next.value;
          pos += 2;
          const valTok = tokens[pos];
          if (!valTok) break;

          if (valTok.type === 'lbrace') {
            pos++;
            children.push({
              type: 'block',
              key,
              op,
              children: parseBlock(false),
            });
          } else if (valTok.type === 'word' || valTok.type === 'string') {
            pos++;
            children.push({
              type: 'prop',
              key,
              op,
              value: valTok.value,
              quoted: Boolean(valTok.quoted),
            });
          }
          continue;
        } else {
          // Bare value inside list
          pos++;
          children.push({
            type: 'value',
            value: tok.value,
            quoted: Boolean(tok.quoted),
          });
          continue;
        }
      }

      // Skip unexpected token safely
      pos++;
    }
    return children;
  }

  return {
    type: 'root',
    children: parseBlock(true),
  };
}

function formatScalar(val, quoted) {
  const str = String(val ?? '');
  if (quoted || str === '' || /[\s{}#="<>]/.test(str)) {
    return `"${str.replace(/\\/g, '\\\\').replace(/"/g, '\\"')}"`;
  }
  return str;
}

export function serializeClausewitz(node, indent = 0) {
  const pad = '\t'.repeat(indent);

  if (node.type === 'root') {
    return (node.children || []).map((c) => serializeClausewitz(c, 0)).join('\n') + '\n';
  }

  if (node.type === 'comment') {
    return `${pad}# ${node.value}`;
  }

  if (node.type === 'value') {
    return `${pad}${formatScalar(node.value, node.quoted)}`;
  }

  if (node.type === 'prop') {
    return `${pad}${node.key} ${node.op || '='} ${formatScalar(node.value, node.quoted)}`;
  }

  if (node.type === 'block') {
    const header = node.key ? `${pad}${node.key} ${node.op || '='} {` : `${pad}{`;
    const children = node.children || [];
    if (children.length === 0) {
      return `${header} }`;
    }
    // Compact single-line for short value-only lists (e.g. provinces = { 1 2 3 })
    const allSimpleValues =
      children.length <= 8 &&
      children.every((c) => c.type === 'value') &&
      children.map((c) => String(c.value)).join(' ').length < 60;
    if (allSimpleValues) {
      const inner = children.map((c) => formatScalar(c.value, c.quoted)).join(' ');
      return `${header} ${inner} }`;
    }
    const inner = children.map((c) => serializeClausewitz(c, indent + 1)).join('\n');
    return `${header}\n${inner}\n${pad}}`;
  }

  return '';
}

// Helper utilities for working with AST nodes
export function getProp(block, key) {
  return (block?.children || []).find((c) => c.type === 'prop' && c.key === key)?.value;
}

export function getProps(block, key) {
  return (block?.children || []).filter((c) => c.type === 'prop' && c.key === key).map((c) => c.value);
}

export function getBlock(block, key) {
  return (block?.children || []).find((c) => c.type === 'block' && c.key === key);
}

export function getBlocks(block, key) {
  return (block?.children || []).filter((c) => c.type === 'block' && c.key === key);
}
