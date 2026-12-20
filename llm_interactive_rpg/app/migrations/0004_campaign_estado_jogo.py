from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("app", "0003_campaign_tema_inicial_abertura")]

    operations = [
        migrations.AddField(
            model_name="campaign",
            name="estado_jogo",
            field=models.JSONField(blank=True, default=dict),
        ),
    ]
