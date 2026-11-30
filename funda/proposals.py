"""Reusable proposal text and unsigned PDF, based on the supplied proposal."""
import io
from pathlib import Path
from datetime import date
from xml.sax.saxutils import escape

from funda.references import reference

ROOT = Path(__file__).resolve().parents[1]
MONTHS = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']


def spanish_date(value):
    d = date.fromisoformat(value)
    return f'{d.day} de {MONTHS[d.month - 1]} de {d.year}'


def template():
    return reference('assets/proposal-template.json')


def validate_proposal(data, p):
    from funda.ledger import active_students
    people = active_students(data)
    if p.get('template', 'nomination') not in ('nomination', 'renewal', 'custom'):
        raise ValueError('Seleccione el tipo de propuesta.')
    if p.get('template') == 'custom':
        for field in ('title', 'proposer', 'submitted', 'session', 'grounds', 'considerations', 'agreement'):
            p[field] = str(p.get(field, '')).strip()
            if not p[field]:
                raise ValueError('Complete el título, proponente, sesión y contenido de la propuesta.')
        date.fromisoformat(p['submitted'])
        p['students'] = []
        p['people'] = []
        return p
    for field in ('title', 'proposer', 'submitted', 'session', 'start', 'end', 'project', 'duties', 'rate', 'currency'):
        if not str(p.get(field, '')).strip():
            raise ValueError('Complete todos los datos de la propuesta y la sesión prevista.')
    date.fromisoformat(p['submitted']); date.fromisoformat(p['start']); date.fromisoformat(p['end'])
    if p['start'] > p['end']:
        raise ValueError('Revise las fechas del nombramiento propuesto.')
    if not p.get('students') or len(p['students']) != len(set(p['students'])) or any(id not in people for id in p['students']):
        raise ValueError('Seleccione al menos un estudiante registrado, sin duplicados.')
    if any(not people[id].get('identity') for id in p['students']):
        raise ValueError('Complete la identificación de cada estudiante antes de generar la propuesta.')
    from funda.ledger import money
    p['rate'] = money(p['rate'])
    if p['currency'] not in ('CRC', 'USD'):
        raise ValueError('Seleccione CRC o USD.')
    snapshot = [{key: people[id].get(key, '') for key in ('name', 'identity', 'reference')} for id in p['students']]
    if p.get('people') is not None and p['people'] != snapshot:
        raise ValueError('Un perfil cambió desde la vista previa. Prepare de nuevo la propuesta antes de guardarla.')
    p['people'] = snapshot
    return p


def sections(p):
    if p.get('template') == 'custom':
        return [(label, [line.strip() for line in p[field].splitlines() if line.strip()]) for label, field in
                [('Resultando que', 'grounds'), ('Considerando que', 'considerations'), ('Propuesta de acuerdo', 'agreement')]]
    action = 'renovar el nombramiento de' if p.get('template') == 'renewal' else 'nombrar a'
    names = [f"{e['name']}. Cédula: {e['identity']}" + (f", carné {e['reference']}" if e.get('reference') else '') for e in p['people']]
    period = f"del {spanish_date(p['start'])} hasta el {spanish_date(p['end'])}"
    rate = f"{p['currency']} {float(p['rate']):,.2f} por hora"
    return [
        ('Resultando que', template()['grounds']),
        ('Considerando que', [p['duties'],
            'Se requiere de un acuerdo del Comité Técnico de la Escuela de Ingeniería Electromecánica para formalizar el nombramiento de personas estudiantes asistentes.',
            f'Se solicita {action} las siguientes personas estudiantes {period}:', *names,
            f"Se propone reconocer {rate}, con cargo al proyecto {p['project']}."]),
        ('Propuesta de acuerdo', [f'{action.capitalize()} las siguientes personas estudiantes {period}:', *names,
            f"Definir el pago por reconocer como {rate}, con cargo al proyecto {p['project']}.",
            'Comunicar a FUNDATEC.']),
    ]


def proposal_text(p):
    lines = [template()['school'], 'Propuesta para Comité Técnico', '',
        'Nombre de la propuesta: ' + p['title'], 'Proponente(s): ' + p['proposer'],
        'Fecha de envío: ' + spanish_date(p['submitted']), 'Sesión prevista: ' + p['session']]
    for title, paragraphs in sections(p):
        lines.extend(['', title + ':', *paragraphs])
    return '\n'.join(lines)


def proposal_pdf(p):
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from reportlab.lib.pagesizes import letter
    for font, filename in [('Proposal', 'LiberationSans-Regular.ttf'), ('Proposal-Bold', 'LiberationSans-Bold.ttf')]:
        if font not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(font, str(ROOT / 'assets/fonts' / filename)))
    pdfmetrics.registerFontFamily('Proposal', normal='Proposal', bold='Proposal-Bold')
    body = ParagraphStyle('Body', fontName='Proposal', fontSize=10.5, leading=14, spaceAfter=7, alignment=TA_JUSTIFY)
    heading = ParagraphStyle('Heading', parent=body, fontName='Proposal-Bold', fontSize=12, leading=16, spaceBefore=12, spaceAfter=8, keepWithNext=True)
    title = ParagraphStyle('Title', parent=body, fontName='Proposal-Bold', fontSize=16, leading=20, spaceAfter=8, alignment=TA_CENTER)
    meta = ParagraphStyle('Meta', parent=body, fontSize=10, leading=13, spaceAfter=0, alignment=TA_LEFT)
    def para(text, style=body):
        return Paragraph(escape(text).replace('\n', '<br/>'), style)
    content = [para(template()['school'], title), para('Propuesta para Comité Técnico', title), Spacer(1, 12)]
    rows = [('Nombre de la propuesta', p['title']), ('Proponente(s)', p['proposer']),
            ('Fecha de envío a Comité Técnico', spanish_date(p['submitted'])), ('Para incluir en sesión', p['session'])]
    table = Table([[para(a, meta), para(b, meta)] for a, b in rows], colWidths=[2 * inch, 4.5 * inch])
    table.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'), ('BOX', (0, 0), (-1, -1), .5, colors.HexColor('#777777')),
        ('INNERGRID', (0, 0), (-1, -1), .3, colors.HexColor('#aaaaaa')), ('LEFTPADDING', (0, 0), (-1, -1), 7),
        ('RIGHTPADDING', (0, 0), (-1, -1), 7), ('TOPPADDING', (0, 0), (-1, -1), 7), ('BOTTOMPADDING', (0, 0), (-1, -1), 7)]))
    content.append(table)
    for label, paragraphs in sections(p):
        content.append(para(label, heading))
        for text in paragraphs:
            content.append(para(text))
    out = io.BytesIO()
    def footer(canvas, doc):
        canvas.saveState(); canvas.setFont('Proposal', 9)
        canvas.drawRightString(letter[0] - inch, .55 * inch, str(doc.page))
        canvas.restoreState()
    SimpleDocTemplate(out, pagesize=letter, topMargin=inch, bottomMargin=inch, leftMargin=inch, rightMargin=inch,
        title=p['title'], author=p['proposer']).build(content, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()
