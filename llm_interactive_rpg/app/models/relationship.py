"cria uma relação entre entidades"
"""Lógica do rancor entre NPCs
Estrutura da relação
Cada relação passa a ter dois lados: quem sente e sobre quem. Quem sente pode ser um NPC. Sobre quem pode ser o jogador ou outro NPC. Cada par tem um único registro, com afinidade, rancor e a data da última interação.
Quando um evento acontece
O jogo identifica quem fez, quem sofreu e quem estava por perto. Quem sofreu ganha o rancor completo. As testemunhas ganham uma parte menor, por exemplo metade, e só se tiverem afinidade com a vítima. Isso cria o efeito de fofoca: o que o jogador faz na frente de um NPC chega aos amigos dele.
Decaimento
O rancor diminui com o tempo, uma vez por dia, para os NPCs poderem perdoar. Quanto maior a afinidade, mais rápido o perdão.
Efeito no comportamento
O rancor muda o que o NPC faz. Com o jogador, sobe o preço e muda o tom da fala. Entre NPCs, rancor alto faz um recusar negócio, evitar o outro ou até provocar conflito.
Evitando bola de neve
• Definir um teto de rancor, para ninguém ficar com ódio infinito.
• Reduzir o rancor que se espalha a cada salto de fofoca, para a notícia perder força conforme viaja pela vila.
• Limitar quantas vezes o mesmo evento pode ser repassado.
• Permitir ações de reparação, como presentes, ajudas e pedidos de desculpa, que baixam o rancor mais rápido."""
