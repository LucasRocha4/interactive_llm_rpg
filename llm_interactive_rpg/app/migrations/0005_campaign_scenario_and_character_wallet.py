from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("app", "0004_campaign_estado_jogo")]

    operations = [
        migrations.AddField(
            model_name="campaign",
            name="cenario_inicial",
            field=models.CharField(blank=True, max_length=32),
        ),
        migrations.AddField(
            model_name="character",
            name="ouro",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="character",
            name="divida",
            field=models.PositiveIntegerField(default=0),
        ),
    ]
