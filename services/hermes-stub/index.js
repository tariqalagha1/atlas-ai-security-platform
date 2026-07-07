const http = require('http');
const PORT = process.env.PORT || 4101;
const server = http.createServer((req, res) => {
  if (req.url === '/health') { res.writeHead(200).end(JSON.stringify({status:'ok',service:'hermes-stub'})); return; }
  res.writeHead(200, {'Content-Type':'application/json'});
  res.end(JSON.stringify({service:'hermes-stub',version:'0.1.0',status:'running'}));
});
server.listen(PORT, () => console.log(`Hermes Stub listening on ${PORT}`));
