from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("app", "0005_campaign_scenario_and_character_wallet")]

    operations = [
        migrations.AddField(
            model_name="character",
            name="arma_favorita_id",
            field=models.CharField(blank=True, max_length=60),
        ),
    ]
