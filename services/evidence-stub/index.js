const http = require('http');
const PORT = process.env.PORT || 4103;
const server = http.createServer((req, res) => {
  if (req.url === '/health') { res.writeHead(200).end(JSON.stringify({status:'ok',service:'evidence-stub'})); return; }
  res.writeHead(200, {'Content-Type':'application/json'});
  res.end(JSON.stringify({service:'evidence-stub',version:'0.1.0',status:'running'}));
});
server.listen(PORT, () => console.log(`Evidence Stub listening on ${PORT}`));
