from django.db import models
from django.utils.translation import ugettext_lazy as _

from django.contrib.auth import get_user_model
from django.utils import timezone
from django.core.exceptions import ValidationError
from django.urls import reverse
from audit_log.models import AuditLogHistory  # si vous utilisez django-audit-log
from django.utils.text import slugify
import uuid

User = get_user_model()

# Constantes pour les choix
TYPE_AFFAIRE_CHOICES = [
    ('CIVIL', 'Civil'),
    ('PENAL', 'Pénal'),
    ('COMMERCIAL', 'Commercial'),
    ('FAMILLE', 'Droit de la famille'),
    ('TRAVAIL', 'Droit du travail'),
    ('ADMINISTRATIF', 'Administratif'),
]

STATUT_DOSSIER_CHOICES = [
    ('EN_COURS', 'En cours'),
    ('CLOTURE', 'Clôturé'),
    ('EN_ATTENTE', 'En attente'),
    ('SUSPENDU', 'Suspendu'),
    ('URGENT', 'Urgent'),
]

TYPE_PARTIE_CHOICES = [
    ('DEMANDEUR', 'Demandeur'),
    ('DEFENDEUR', 'Défendeur'),
    ('TEMOIN', 'Témoin'),
    ('DETENU', 'Détenu'),
]

TYPE_CONDAMNATION_CHOICES = [
    ('PRISON_FERME', 'Prison ferme'),
    ('SURSIS', 'Sursis'),
    ('AMENDE', 'Amende'),
    ('TIG', 'Travail d’intérêt général'),
    ('BRACELET', 'Bracelet électronique'),
    ('SEMI_LIBERTE', 'Semi-liberté'),
    ('PLACEMENT_EXTERIEUR', 'Placement extérieur'),
    ('LIBERATION_CONDITIONNELLE', 'Libération conditionnelle'),
]


class EtablissementPenitentiaire(models.Model):
    nom = models.CharField(max_length=255, unique=True)
    code = models.CharField(max_length=20, unique=True)  # ex: BA123
    adresse = models.TextField(blank=True, null=True)
    telephone = models.CharField(max_length=20, blank=True, null=True)
    email = models.EmailField(blank=True, null=True)
    type_etablissement = models.CharField(
        max_length=50,
        choices=[
            ('MAISON_ARRET', 'Maison d’arrêt'),
            ('CENTRE_DETENTION', 'Centre de détention'),
            ('MAISON_CENTRALE', 'Maison centrale'),
            ('QUARTIER_FEMMES', 'Quartier femmes'),
            ('CIP', 'Centre de semi-liberté'),
        ],
        default='MAISON_ARRET'
    )

    def __str__(self):
        return f"{self.nom} ({self.code})"

    class Meta:
        verbose_name = "Établissement pénitentiaire"
        verbose_name_plural = "Établissements pénitentiaires"
        ordering = ['nom']
        
class Personne(models.Model):
    nom = models.CharField(max_length=100)
    prenom = models.CharField(max_length=100)
    date_naissance = models.DateField(blank=True, null=True)
    lieu_naissance = models.CharField(max_length=255, blank=True, null=True)
    nationalite = models.CharField(max_length=50, blank=True, null=True)
    adresse = models.TextField(blank=True, null=True)
    telephone = models.CharField(max_length=20, blank=True, null=True)
    email = models.EmailField(blank=True, null=True)
    numero_casier = models.CharField(max_length=50, blank=True, null=True, verbose_name="Numéro de casier judiciaire")
    est_detenu = models.BooleanField(default=False)
    etablissement_detention = models.ForeignKey(
        EtablissementPenitentiaire,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='personnes_detenues'
    )
    date_ecrou = models.DateField(blank=True, null=True, verbose_name="Date d'écrou")
    numero_ecrou = models.CharField(max_length=50, blank=True, null=True)

    def __str__(self):
        return f"{self.prenom} {self.nom}"

    class Meta:
        verbose_name = "Personne impliquée"
        verbose_name_plural = "Personnes impliquées"
        ordering = ['nom', 'prenom']
        
        
        
class Dossier(models.Model):
    numero = models.CharField(max_length=50, unique=True, editable=False)  # généré automatiquement
    slug = models.SlugField(max_length=255, unique=True, blank=True)
    type_affaire = models.CharField(max_length=50, choices=TYPE_AFFAIRE_CHOICES)
    titre = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    statut = models.CharField(max_length=20, choices=STATUT_DOSSIER_CHOICES, default='EN_COURS')
    date_ouverture = models.DateTimeField(default=timezone.now)
    date_derniere_modification = models.DateTimeField(auto_now=True)
    date_cloture = models.DateTimeField(blank=True, null=True)
    avocats = models.ManyToManyField(User, related_name='dossiers_assignes', limit_choices_to={'role__in': ['AVOCAT', 'JUGE']})
    juge = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='dossiers_juges', limit_choices_to={'role': 'JUGE'})
    montant_litige = models.DecimalField(max_digits=12, decimal_places=2, blank=True, null=True, verbose_name="Montant (€)")

    # Champs techniques
    cree_par = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='dossiers_crees')
    date_creation = models.DateTimeField(default=timezone.now)

    def save(self, *args, **kwargs):
        if not self.numero:
            self.numero = self.generer_numero()
        if not self.slug:
            self.slug = slugify(f"{self.numero}-{self.titre[:50]}")
        super().save(*args, **kwargs)

    def generer_numero(self):
        """Génère un numéro unique : TYPE/ANNEE/SEQ (ex: PENAL/2025/0001)"""
        annee = timezone.now().year
        dernier = Dossier.objects.filter(
            numero__startswith=f"{self.type_affaire}/{annee}/"
        ).order_by('numero').last()

        if dernier:
            # Extraire le numéro séquentiel
            try:
                dernier_num = int(dernier.numero.split('/')[-1])
                nouveau_num = dernier_num + 1
            except (ValueError, IndexError):
                nouveau_num = 1
        else:
            nouveau_num = 1

        return f"{self.type_affaire}/{annee}/{nouveau_num:04d}"

    def __str__(self):
        return f"{self.numero} - {self.titre}"

    def get_absolute_url(self):
        return reverse('dossiers:detail', kwargs={'slug': self.slug})

    class Meta:
        verbose_name = "Dossier judiciaire"
        verbose_name_plural = "Dossiers judiciaires"
        ordering = ['-date_ouverture']
        
        
class PartieDansDossier(models.Model):
    dossier = models.ForeignKey(Dossier, on_delete=models.CASCADE, related_name='parties')
    personne = models.ForeignKey(Personne, on_delete=models.CASCADE, related_name='implications')
    type_partie = models.CharField(max_length=20, choices=TYPE_PARTIE_CHOICES)
    description_role = models.TextField(blank=True, null=True)  # ex: "Témoin principal", "Défendeur principal"

    class Meta:
        verbose_name = "Partie dans le dossier"
        verbose_name_plural = "Parties dans les dossiers"
        unique_together = ('dossier', 'personne', 'type_partie')  # évite les doublons

    def __str__(self):
        return f"{self.personne} ({self.get_type_partie_display()}) dans {self.dossier}"
    
    

class Condamnation(models.Model):
    dossier = models.ForeignKey(Dossier, on_delete=models.CASCADE, related_name='condamnations')
    personne = models.ForeignKey(Personne, on_delete=models.CASCADE, related_name='condamnations', limit_choices_to={'est_detenu': True})
    type_condamnation = models.CharField(max_length=50, choices=TYPE_CONDAMNATION_CHOICES)
    duree_peine_jours = models.PositiveIntegerField(help_text="Durée en jours (0 si amende ou autre)", default=0)
    date_prononce = models.DateField()
    date_incarceration = models.DateField(blank=True, null=True)
    date_liberte_prevue = models.DateField(blank=True, null=True, help_text="Calculée automatiquement")
    etablissement_penitentiaire = models.ForeignKey(EtablissementPenitentiaire, on_delete=models.SET_NULL, null=True, blank=True)
    amende_euros = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True)
    est_definitive = models.BooleanField(default=False, help_text="Passée en force de chose jugée")

    # Suivi des remises de peine
    remise_peine_jours = models.PositiveIntegerField(default=0, help_text="Total des remises accordées")
    date_derniere_remise = models.DateField(blank=True, null=True)

    # Libération conditionnelle
    est_libere_conditionnellement = models.BooleanField(default=False)
    date_liberte_conditionnelle = models.DateField(blank=True, null=True)
    conditions_liberte = models.TextField(blank=True, null=True)

    # Comportement et projets
    comportement_detention = models.TextField(blank=True, null=True, help_text="Rapport de comportement en détention")
    projet_reinsertion = models.TextField(blank=True, null=True)

    def calculer_date_liberte_prevue(self):
        if self.date_incarceration and self.duree_peine_jours:
            jours_effectifs = self.duree_peine_jours - self.remise_peine_jours
            return self.date_incarceration + timezone.timedelta(days=jours_effectifs)
        return None

    def save(self, *args, **kwargs):
        # Calcul automatique de la date de libération prévue
        if self.date_incarceration and self.duree_peine_jours:
            self.date_liberte_prevue = self.calculer_date_liberte_prevue()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Condamnation de {self.personne} dans {self.dossier} - {self.get_type_condamnation_display()}"

    class Meta:
        verbose_name = "Condamnation"
        verbose_name_plural = "Condamnations"
        ordering = ['-date_prononce']
        
        
class RemisePeine(models.Model):
    condamnation = models.ForeignKey(Condamnation, on_delete=models.CASCADE, related_name='remises')
    nombre_jours = models.PositiveIntegerField()
    motif = models.TextField()
    date_decision = models.DateField(default=timezone.now)
    decide_par = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, limit_choices_to={'role__in': ['JUGE', 'ADMIN_PENIT']})
    document_decision = models.FileField(upload_to='remises_peine/', blank=True, null=True)

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        # Mettre à jour la condamnation parente
        condamnation = self.condamnation
        total_remises = RemisePeine.objects.filter(condamnation=condamnation).aggregate(
            total=models.Sum('nombre_jours')
        )['total'] or 0
        condamnation.remise_peine_jours = total_remises
        condamnation.date_derniere_remise = self.date_decision
        condamnation.save()

    def __str__(self):
        return f"Remise de {self.nombre_jours} jours pour {self.condamnation.personne}"

    class Meta:
        verbose_name = "Remise de peine"
        verbose_name_plural = "Remises de peine"
        ordering = ['-date_decision']
        
class LienDossier(models.Model):
    dossier_source = models.ForeignKey(Dossier, on_delete=models.CASCADE, related_name='liens_sortants')
    dossier_cible = models.ForeignKey(Dossier, on_delete=models.CASCADE, related_name='liens_entrants')
    type_lien = models.CharField(
        max_length=50,
        choices=[
            ('APPEL', 'Appel'),
            ('RENVOI', 'Renvoi'),
            ('LIE', 'Lié'),
            ('PREJUDICE', 'Préjudice lié'),
            ('MIS_EN_ETAT', 'Mis en état avec'),
        ],
        default='LIE'
    )
    description = models.TextField(blank=True, null=True)

    class Meta:
        verbose_name = "Lien entre dossiers"
        verbose_name_plural = "Liens entre dossiers"
        unique_together = ('dossier_source', 'dossier_cible')

    def __str__(self):
        return f"{self.dossier_source} → {self.dossier_cible} ({self.get_type_lien_display()})"
    
    
    
    
