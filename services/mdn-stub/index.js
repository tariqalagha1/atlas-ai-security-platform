const http = require('http');
const PORT = process.env.PORT || 4102;
const server = http.createServer((req, res) => {
  if (req.url === '/health') { res.writeHead(200).end(JSON.stringify({status:'ok',service:'mdn-stub'})); return; }
  res.writeHead(200, {'Content-Type':'application/json'});
  res.end(JSON.stringify({service:'mdn-stub',version:'0.1.0',status:'running'}));
});
server.listen(PORT, () => console.log(`MDN Stub listening on ${PORT}`));
