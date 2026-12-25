/**
 * Clausewitz (Paradox Script) AST Parser & Serializer
 * Supports HOI4 1.20 syntax: comments, operators (=, <, >, <=, >=, !=),
 * quoted strings (preserving \n/\t), rgb/hsv color blocks, nested blocks,
 * bare lists, duplicate keys, and line/column diagnostics.
 */

export function stripBom(text) {
  return text && text.charCodeAt(0) === 0xfeff ? text.slice(1) : String(text ?? '');
}

export function tokenize(input) {
  const text = stripBom(input);
  const tokens = [];
  let i = 0;
  let line = 1;
  let col = 1;
  const len = text.length;

  const advance = (n = 1) => {
    for (let k = 0; k < n && i < len; k++) {
      if (text[i] === '\n') {
        line++;
        col = 1;
      } else {
        col++;
      }
      i++;
    }
  };

  while (i < len) {
    const ch = text[i];

    // Whitespace
    if (ch === ' ' || ch === '\t' || ch === '\r' || ch === '\n') {
      advance(1);
      continue;
    }

    const startLine = line;
    const startCol = col;

    // Comment
    if (ch === '#') {
      advance(1);
      const start = i;
      while (i < len && text[i] !== '\n') advance(1);
      tokens.push({
        type: 'comment',
        value: text.slice(start, i).replace(/\r$/, '').trim(),
        line: startLine,
        col: startCol,
      });
      continue;
    }

    // Braces
    if (ch === '{') {
      tokens.push({ type: 'lbrace', value: '{', line: startLine, col: startCol });
      advance(1);
      continue;
    }
    if (ch === '}') {
      tokens.push({ type: 'rbrace', value: '}', line: startLine, col: startCol });
      advance(1);
      continue;
    }

    // Operators (=, <, >, <=, >=, !=, ==)
    if (ch === '=' || ch === '<' || ch === '>' || (ch === '!' && text[i + 1] === '=')) {
      if ((ch === '<' || ch === '>' || ch === '!' || ch === '=') && text[i + 1] === '=') {
        tokens.push({ type: 'op', value: ch + '=', line: startLine, col: startCol });
        advance(2);
      } else {
        tokens.push({ type: 'op', value: ch, line: startLine, col: startCol });
        advance(1);
      }
      continue;
    }

    // Quoted string — only unescape \" and \\, preserve \n, \t, etc. literally for HOI4
    if (ch === '"') {
      advance(1);
      let str = '';
      let closed = false;
      while (i < len) {
        if (text[i] === '\\' && i + 1 < len) {
          const nextCh = text[i + 1];
          if (nextCh === '"' || nextCh === '\\') {
            str += nextCh;
          } else {
            str += '\\' + nextCh;
          }
          advance(2);
        } else if (text[i] === '"') {
          advance(1);
          closed = true;
          break;
        } else {
          str += text[i];
          advance(1);
        }
      }
      tokens.push({
        type: 'string',
        value: str,
        quoted: true,
        unclosed: !closed,
        line: startLine,
        col: startCol,
      });
      continue;
    }

    // Bare word / number / identifier
    const start = i;
    while (i < len && !' \t\r\n{}#="<>'.includes(text[i])) {
      if (text[i] === '!' && text[i + 1] === '=') break;
      advance(1);
    }
    const word = text.slice(start, i);
    tokens.push({ type: 'word', value: word, quoted: false, line: startLine, col: startCol });
  }

  return tokens;
}

const COLOR_PREFIXES = new Set(['rgb', 'hsv', 'RGB', 'HSV']);

/**
 * AST Node representation:
 * {
 *   type: 'root' | 'block' | 'prop' | 'value' | 'comment',
 *   key?: string | null,
 *   op?: '=' | '<' | '>' | '<=' | '>=' | '!=' | '==' | null,
 *   colorType?: 'rgb' | 'hsv',
 *   value?: string | number | boolean,
 *   quoted?: boolean,
 *   children?: Node[],
 *   diagnostics?: { line: number, col: number, message: string }[]
 * }
 */
export function parseClausewitz(input) {
  const tokens = tokenize(input);
  const diagnostics = [];
  let pos = 0;

  for (const t of tokens) {
    if (t.unclosed) {
      diagnostics.push({ line: t.line, col: t.col, message: 'Незакритий рядок у лапках (")' });
    }
  }

  function parseBlock(isRoot = false, openTok = null) {
    const children = [];
    let closedProperly = isRoot;

    while (pos < tokens.length) {
      const tok = tokens[pos];

      if (tok.type === 'rbrace') {
        pos++;
        if (isRoot) {
          diagnostics.push({ line: tok.line, col: tok.col, message: 'Зайва закриваюча дужка "}"' });
          continue;
        }
        closedProperly = true;
        break;
      }

      if (tok.type === 'comment') {
        children.push({ type: 'comment', value: tok.value });
        pos++;
        continue;
      }

      if (tok.type === 'lbrace') {
        pos++;
        children.push({ type: 'block', key: null, op: null, children: parseBlock(false, tok) });
        continue;
      }

      if (tok.type === 'word' || tok.type === 'string') {
        // Peek next non-comment token to see if it's an operator
        let look = pos + 1;
        const skippedBeforeOp = [];
        while (look < tokens.length && tokens[look].type === 'comment') {
          skippedBeforeOp.push({ type: 'comment', value: tokens[look].value });
          look++;
        }

        if (look < tokens.length && tokens[look].type === 'op') {
          const key = tok.value;
          const op = tokens[look].value;
          pos = look + 1;

          // Collect any comments between operator and value
          const skippedAfterOp = [];
          while (pos < tokens.length && tokens[pos].type === 'comment') {
            skippedAfterOp.push({ type: 'comment', value: tokens[pos].value });
            pos++;
          }

          if (skippedBeforeOp.length) children.push(...skippedBeforeOp);
          if (skippedAfterOp.length) children.push(...skippedAfterOp);

          const valTok = tokens[pos];
          if (!valTok) {
            diagnostics.push({ line: tok.line, col: tok.col, message: `Очікувалось значення після "${key} ${op}"` });
            break;
          }

          if (valTok.type === 'lbrace') {
            pos++;
            children.push({
              type: 'block',
              key,
              op,
              children: parseBlock(false, valTok),
            });
          } else if (
            valTok.type === 'word' &&
            COLOR_PREFIXES.has(valTok.value) &&
            tokens[pos + 1]?.type === 'lbrace'
          ) {
            const colorType = valTok.value.toLowerCase();
            const lbraceTok = tokens[pos + 1];
            pos += 2;
            children.push({
              type: 'block',
              key,
              op,
              colorType,
              children: parseBlock(false, lbraceTok),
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
          } else {
            diagnostics.push({
              line: valTok.line,
              col: valTok.col,
              message: `Неочікуваний токен "${valTok.value}" після "${key} ${op}"`,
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

      diagnostics.push({ line: tok.line, col: tok.col, message: `Неочікуваний токен "${tok.value}"` });
      pos++;
    }

    if (!closedProperly && openTok) {
      diagnostics.push({
        line: openTok.line,
        col: openTok.col,
        message: 'Незакритий блок "{" (відсутня "}")',
      });
    }

    return children;
  }

  return {
    type: 'root',
    children: parseBlock(true),
    diagnostics,
  };
}

function formatScalar(val, quoted) {
  const str = String(val ?? '');
  if (quoted || str === '' || /[\s{}#="<>]/.test(str)) {
    // Only escape unescaped quotes; preserve existing \n, \t, \\ sequences cleanly
    const escaped = str.replace(/(?<!\\)"/g, '\\"');
    return `"${escaped}"`;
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
    const colorPrefix = node.colorType ? `${node.colorType} ` : '';
    const header = node.key ? `${pad}${node.key} ${node.op || '='} ${colorPrefix}{` : `${pad}${colorPrefix}{`;
    const children = node.children || [];
    if (children.length === 0) {
      return `${header} }`;
    }
    // Compact single-line for short value-only lists (e.g. provinces = { 1 2 3 } or color = rgb { 200 100 50 })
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
