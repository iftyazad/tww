const express = require('express');
const bodyParser = require('body-parser');
const cors = require('cors');
const OpenAI = require('openai');

const app = express();
const openai = new OpenAI();

app.use(cors());
app.use(bodyParser.json());

app.get('/healthz', (_req, res) => {
  res.sendStatus(200);
});

app.post('/chat', async (req, res) => {
  const message = req.body?.message;
  if (typeof message !== 'string' || !message.trim()) {
    return res.status(400).send('A message is required');
  }

  try {
    const completion = await openai.chat.completions.create({
      model: 'gpt-4',
      messages: [
        { role: 'system', content: 'You are a tire, wheel, and rim expert assistant for a company called TWW Distribution. Be helpful, clear, and professional.' },
        { role: 'user', content: message },
      ],
    });
    res.json({ response: completion.choices[0].message.content });
  } catch (error) {
    console.error('OpenAI chat request failed', error.status ?? 'no HTTP status');
    res.status(500).send('Error communicating with AI');
  }
});

const port = Number(process.env.PORT || 3000);
const server = app.listen(port, '0.0.0.0', () => {
  console.log(`TWW Chatbot server running on port ${server.address().port}`);
});
